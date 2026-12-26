from __future__ import annotations

from datetime import datetime, timezone
import gc
import os
import platform
import random
import secrets
import statistics
import sys
import time
import tracemalloc
from typing import Any, Callable, Sequence

from team_workbench.datasets import build_search_target
from team_workbench.instrumentation import measure_operations, verify_algorithm_stability
from team_workbench.models import (
    RUN_ERROR,
    RUN_FAILED_VERIFICATION,
    RUN_INELIGIBLE,
    RUN_OK,
    RUN_SKIPPED,
    RUN_TIMEOUT,
    STATUS_COMPLETE,
    STATUS_INCOMPLETE,
    TASK_SEARCHING,
    TASK_SORTING,
    VARIANT_STANDARD,
    VARIANT_WITH_SORTING_COST,
    AggregateRecord,
    AlgorithmSpec,
    Constraints,
    Dataset,
    ExperimentConfig,
    ExperimentResult,
    RawRun,
    SearchTarget,
    StabilityCheckResult,
)
from team_workbench.registry import AlgorithmRegistry, check_eligibility

ProgressCallback = Callable[[int, int, str], None]
CancelCheck = Callable[[], bool]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def capture_environment(config: ExperimentConfig) -> dict[str, Any]:
    """Record local machine, Python runtime, and GC policy (Section 3.5 & FR-07)."""
    return {
        "python_version": sys.version.split()[0],
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "gc_policy": "disabled_during_timing" if config.disable_gc_during_timing else "default",
        "note": "Local Python/runtime evidence only; not hardware-independent.",
    }


def compute_quartiles(values: Sequence[float]) -> tuple[float | None, float | None, float | None, float | None]:
    """Return (median, q1, q3, iqr) for Section 3.5 & 3.9 reporting."""
    if not values:
        return None, None, None, None
    ordered = sorted(float(v) for v in values)
    med = statistics.median(ordered)
    if len(ordered) == 1:
        return med, ordered[0], ordered[0], 0.0
    n = len(ordered)
    mid = n // 2
    lower = ordered[:mid]
    upper = ordered[mid:] if n % 2 == 0 else ordered[mid + 1 :]
    q1 = statistics.median(lower) if lower else ordered[0]
    q3 = statistics.median(upper) if upper else ordered[-1]
    return med, q1, q3, q3 - q1


def verify_sort_output(output: Any, reference: Sequence[Any]) -> str:
    if not isinstance(output, list):
        return f"expected list output, got {type(output).__name__}"
    if len(output) != len(reference):
        return f"length mismatch: expected {len(reference)}, got {len(output)}"
    if output != list(reference):
        return "output does not match Python sorted() reference"
    return ""


def verify_search_output(
    output: Any,
    data: Sequence[Any],
    target: SearchTarget,
    *,
    sorted_copy: Sequence[Any] | None = None,
) -> str:
    if not isinstance(output, int) or isinstance(output, bool):
        return f"expected int index, got {type(output).__name__}"
    seq = sorted_copy if sorted_copy is not None else data
    if not target.expected_present:
        if output != -1:
            return f"expected -1 for absent target, got {output}"
        return ""
    if output < 0 or output >= len(seq):
        return f"returned out-of-range index {output} for present target"
    if seq[output] != target.value:
        return f"data[{output}]={seq[output]!r} != target {target.value!r}"
    return ""


class BenchmarkEngine:
    """Section 3.5 & 3.7 Controlled Benchmark Engine calling the 7 team member classes."""

    def __init__(self, registry: AlgorithmRegistry) -> None:
        self.registry = registry

    def _run_timed_once(
        self,
        spec: AlgorithmSpec,
        data_copy: list[Any],
        target: SearchTarget | None,
        variant: str,
        config: ExperimentConfig,
    ) -> tuple[str, int | None, Any, str]:
        manage_gc = config.disable_gc_during_timing and gc.isenabled()
        if manage_gc:
            gc.collect()
            gc.disable()
        try:
            start_ns = time.perf_counter_ns()
            if spec.task == TASK_SORTING:
                output = spec.callable_fn(data_copy)
            else:
                assert target is not None
                if variant == VARIANT_WITH_SORTING_COST:
                    sorted_data = sorted(data_copy)
                    output = spec.callable_fn(sorted_data, target.value)
                else:
                    output = spec.callable_fn(data_copy, target.value)
            elapsed_ns = time.perf_counter_ns() - start_ns
        except Exception as exc:
            return RUN_ERROR, None, None, f"{type(exc).__name__}: {exc}"
        finally:
            if manage_gc:
                gc.enable()

        if config.run_timeout_seconds is not None and elapsed_ns > config.run_timeout_seconds * 1e9:
            return (
                RUN_TIMEOUT,
                elapsed_ns,
                output,
                f"exceeded run timeout ({config.run_timeout_seconds:g} s)",
            )
        return RUN_OK, elapsed_ns, output, ""

    def _trace_peak_memory_bytes(
        self,
        spec: AlgorithmSpec,
        dataset: Dataset,
        target: SearchTarget | None,
        variant: str,
    ) -> int | None:
        """Separate tracemalloc run (Table 3.3: peak traced Python allocation in bytes)."""
        data_copy = dataset.fresh_copy()
        already = tracemalloc.is_tracing()
        if not already:
            tracemalloc.start()
        try:
            tracemalloc.reset_peak()
            baseline = tracemalloc.get_traced_memory()[0]
            if spec.task == TASK_SORTING:
                spec.callable_fn(data_copy)
            else:
                assert target is not None
                if variant == VARIANT_WITH_SORTING_COST:
                    sorted_data = sorted(data_copy)
                    spec.callable_fn(sorted_data, target.value)
                else:
                    spec.callable_fn(data_copy, target.value)
            peak = tracemalloc.get_traced_memory()[1]
            return max(0, int(peak - baseline))
        except Exception:
            return None
        finally:
            if not already:
                tracemalloc.stop()

    def run_experiment(
        self,
        *,
        task: str,
        datasets: Sequence[Dataset],
        algorithm_keys: Sequence[str] | None = None,
        search_target_modes: Sequence[str] = ("first", "middle", "last", "absent"),
        config: ExperimentConfig | None = None,
        constraints: Constraints | None = None,
        on_progress: ProgressCallback | None = None,
        should_cancel: CancelCheck | None = None,
    ) -> ExperimentResult:
        cfg = config or ExperimentConfig()
        cons = constraints or Constraints()
        started_at = utc_now_iso()
        experiment_id = f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}-{secrets.token_hex(3)}"

        if algorithm_keys is None:
            specs = list(self.registry.for_task(task))
        else:
            specs = [self.registry.get(k) for k in algorithm_keys]
            for s in specs:
                if s.task != task:
                    raise ValueError(f"Algorithm '{s.key}' belongs to task '{s.task}', not '{task}'.")

        cases_per_dataset = 1 if task == TASK_SORTING else len(search_target_modes)
        planned_runs = len(datasets) * cases_per_dataset * len(specs) * cfg.repetitions
        completed_runs = 0

        raw_runs: list[RawRun] = []
        aggregates: list[AggregateRecord] = []
        defects: list[dict[str, Any]] = []
        stability_checks: dict[str, StabilityCheckResult] = {}

        if task == TASK_SORTING and cfg.check_stability:
            for spec in specs:
                check = verify_algorithm_stability(spec)
                stability_checks[spec.key] = check
                if check.checked and check.declared_stable is True and check.empirically_stable is False:
                    defects.append(
                        {
                            "kind": "stability",
                            "algorithm": spec.key,
                            "detail": check.note,
                        }
                    )

        cancelled = False
        status_detail = ""

        for ds_idx, dataset in enumerate(datasets):
            if should_cancel and should_cancel():
                cancelled = True
                break

            cases: list[tuple[str, SearchTarget | None]]
            if task == TASK_SORTING:
                cases = [("", None)]
            else:
                cases = [
                    (mode, build_search_target(dataset, mode, seed=cfg.order_seed + ds_idx))
                    for mode in search_target_modes
                ]

            for case_idx, (target_mode, target) in enumerate(cases):
                if should_cancel and should_cancel():
                    cancelled = True
                    break

                reference_sorted = sorted(dataset.values) if task == TASK_SORTING else None
                rng = random.Random(cfg.order_seed * 1_000_003 + ds_idx * 1_009 + case_idx)

                # Step 2 (Figure 3.2): Validate preconditions & scalability guard
                active_specs: list[tuple[AlgorithmSpec, str]] = []
                active_status: dict[str, str] = {}
                active_reason: dict[str, str] = {}
                pair_rows: dict[str, list[RawRun]] = {}

                for spec in specs:
                    elig = check_eligibility(spec, dataset.features, cons, enforce_preferences=False)
                    if not elig.eligible:
                        reason = "; ".join(elig.reasons)
                        aggregates.append(
                            AggregateRecord(
                                experiment_id=experiment_id,
                                dataset_id=dataset.dataset_id,
                                dataset_label=dataset.label,
                                generator_name=dataset.profile.generator_name,
                                size=dataset.size,
                                task=task,
                                target_mode=target_mode,
                                algorithm=spec.key,
                                algorithm_name=spec.name,
                                owner=spec.owner,
                                variant=elig.variant,
                                status=RUN_INELIGIBLE,
                                valid_runs=0,
                                failed_runs=0,
                                median_time_ns=None,
                                q1_time_ns=None,
                                q3_time_ns=None,
                                iqr_time_ns=None,
                                median_memory_bytes=None,
                                q1_memory_bytes=None,
                                q3_memory_bytes=None,
                                iqr_memory_bytes=None,
                                median_comparisons=None,
                                comparisons_per_element=None,
                                median_data_movements=None,
                                movement_definition=spec.movement_definition,
                                reason=reason,
                            )
                        )
                        completed_runs += cfg.repetitions
                        continue

                    if not spec.scalable and dataset.size > cfg.non_scalable_size_limit:
                        reason = (
                            f"Non-scalable algorithm skipped above n = {cfg.non_scalable_size_limit:,} "
                            f"(dataset n = {dataset.size:,})."
                        )
                        aggregates.append(
                            AggregateRecord(
                                experiment_id=experiment_id,
                                dataset_id=dataset.dataset_id,
                                dataset_label=dataset.label,
                                generator_name=dataset.profile.generator_name,
                                size=dataset.size,
                                task=task,
                                target_mode=target_mode,
                                algorithm=spec.key,
                                algorithm_name=spec.name,
                                owner=spec.owner,
                                variant=elig.variant,
                                status=RUN_SKIPPED,
                                valid_runs=0,
                                failed_runs=0,
                                median_time_ns=None,
                                q1_time_ns=None,
                                q3_time_ns=None,
                                iqr_time_ns=None,
                                median_memory_bytes=None,
                                q1_memory_bytes=None,
                                q3_memory_bytes=None,
                                iqr_memory_bytes=None,
                                median_comparisons=None,
                                comparisons_per_element=None,
                                median_data_movements=None,
                                movement_definition=spec.movement_definition,
                                reason=reason,
                            )
                        )
                        completed_runs += cfg.repetitions
                        continue

                    active_specs.append((spec, elig.variant))
                    active_status[spec.key] = RUN_OK
                    active_reason[spec.key] = "; ".join(elig.notes)
                    pair_rows[spec.key] = []

                sorted_for_search = (
                    sorted(dataset.values)
                    if (
                        task == TASK_SEARCHING
                        and any(v == VARIANT_WITH_SORTING_COST for _, v in active_specs)
                    )
                    else None
                )

                # Step 3 (Figure 3.2): One untimed warm-up per valid algorithm/profile pair (never stored in raw_runs!)
                for _ in range(cfg.warmup_runs):
                    warmup_order = list(active_specs)
                    rng.shuffle(warmup_order)
                    for spec, variant in warmup_order:
                        if active_status[spec.key] != RUN_OK:
                            continue
                        if should_cancel and should_cancel():
                            cancelled = True
                            break
                        if on_progress:
                            on_progress(completed_runs, planned_runs, f"Warm-up: {dataset.label} | {spec.name}")
                        status, _, output, detail = self._run_timed_once(
                            spec, dataset.fresh_copy(), target, variant, cfg
                        )
                        if status == RUN_OK:
                            if task == TASK_SORTING:
                                err = verify_sort_output(output, reference_sorted or [])
                            else:
                                assert target is not None
                                err = verify_search_output(
                                    output,
                                    dataset.values,
                                    target,
                                    sorted_copy=(
                                        sorted_for_search
                                        if variant == VARIANT_WITH_SORTING_COST
                                        else None
                                    ),
                                )
                            if err:
                                active_status[spec.key] = RUN_FAILED_VERIFICATION
                                active_reason[spec.key] = f"warm-up verification failed: {err}"
                                defects.append(
                                    {
                                        "kind": "verification",
                                        "dataset_id": dataset.dataset_id,
                                        "algorithm": spec.key,
                                        "repetition": 0,
                                        "detail": err,
                                    }
                                )
                        else:
                            active_status[spec.key] = status
                            active_reason[spec.key] = detail
                            if status == RUN_ERROR:
                                defects.append(
                                    {
                                        "kind": "error",
                                        "dataset_id": dataset.dataset_id,
                                        "algorithm": spec.key,
                                        "repetition": 0,
                                        "detail": detail,
                                    }
                                )
                    if cancelled:
                        break

                if cancelled:
                    break

                # Measure operations separately (once per deterministic input/algorithm pair)
                op_counts_map: dict[str, tuple[int | None, int | None]] = {}
                if cfg.measure_operations:
                    for spec, variant in active_specs:
                        if active_status[spec.key] != RUN_OK:
                            op_counts_map[spec.key] = (None, None)
                            continue
                        if should_cancel and should_cancel():
                            cancelled = True
                            break
                        try:
                            counts = measure_operations(
                                spec,
                                dataset.values,
                                target=(target.value if target is not None else None),
                                include_sorting_before_search=(
                                    variant == VARIANT_WITH_SORTING_COST
                                ),
                            )
                            op_counts_map[spec.key] = (counts.comparisons, counts.data_movements)
                        except Exception:
                            op_counts_map[spec.key] = (None, None)
                if cancelled:
                    break

                # Step 4 & 5 (Figure 3.2): Ten randomized measured repetitions + verification
                for rep in range(1, cfg.repetitions + 1):
                    if should_cancel and should_cancel():
                        cancelled = True
                        break
                    live_order = [
                        (spec, variant)
                        for spec, variant in active_specs
                        if active_status[spec.key] == RUN_OK
                    ]
                    rng.shuffle(live_order)
                    for pos, (spec, variant) in enumerate(live_order, 1):
                        if should_cancel and should_cancel():
                            cancelled = True
                            break
                        status, elapsed_ns, output, detail = self._run_timed_once(
                            spec, dataset.fresh_copy(), target, variant, cfg
                        )
                        verified = False
                        if status == RUN_OK:
                            if task == TASK_SORTING:
                                err = verify_sort_output(output, reference_sorted or [])
                            else:
                                assert target is not None
                                err = verify_search_output(
                                    output,
                                    dataset.values,
                                    target,
                                    sorted_copy=(
                                        sorted_for_search
                                        if variant == VARIANT_WITH_SORTING_COST
                                        else None
                                    ),
                                )
                            if err:
                                status = RUN_FAILED_VERIFICATION
                                detail = err
                                active_status[spec.key] = RUN_FAILED_VERIFICATION
                                active_reason[spec.key] = err
                                defects.append(
                                    {
                                        "kind": "verification",
                                        "dataset_id": dataset.dataset_id,
                                        "algorithm": spec.key,
                                        "repetition": rep,
                                        "detail": err,
                                    }
                                )
                            else:
                                verified = True
                        else:
                            active_status[spec.key] = status
                            active_reason[spec.key] = detail
                            if status == RUN_ERROR:
                                defects.append(
                                    {
                                        "kind": "error",
                                        "dataset_id": dataset.dataset_id,
                                        "algorithm": spec.key,
                                        "repetition": rep,
                                        "detail": detail,
                                    }
                                )

                        peak_mem = None
                        if verified and cfg.measure_memory:
                            peak_mem = self._trace_peak_memory_bytes(spec, dataset, target, variant)

                        comps, moves = op_counts_map.get(spec.key, (None, None))
                        row = RawRun(
                            experiment_id=experiment_id,
                            dataset_id=dataset.dataset_id,
                            dataset_label=dataset.label,
                            generator_name=dataset.profile.generator_name,
                            size=dataset.size,
                            seed=dataset.profile.seed,
                            task=task,
                            target_mode=target_mode,
                            algorithm=spec.key,
                            algorithm_name=spec.name,
                            owner=spec.owner,
                            variant=variant,
                            repetition=rep,
                            order_position=pos,
                            status=status,
                            verified=verified,
                            elapsed_ns=elapsed_ns if verified else None,
                            peak_memory_bytes=peak_mem if verified else None,
                            comparisons=comps if verified else None,
                            data_movements=moves if verified else None,
                            detail=detail,
                        )
                        raw_runs.append(row)
                        pair_rows[spec.key].append(row)
                        completed_runs += 1
                        if on_progress:
                            on_progress(
                                completed_runs,
                                planned_runs,
                                f"{dataset.label} | rep {rep}/{cfg.repetitions} | {spec.name}",
                            )
                    if cancelled:
                        break

                # Step 6 (Figure 3.2): Aggregate valid runs (median, Q1, Q3, IQR)
                for spec, variant in active_specs:
                    rows = pair_rows[spec.key]
                    valid = [r for r in rows if r.status == RUN_OK and r.verified and r.elapsed_ns is not None]
                    failed = [r for r in rows if not r.verified]

                    times = [float(r.elapsed_ns) for r in valid if r.elapsed_ns is not None]
                    mems = [float(r.peak_memory_bytes) for r in valid if r.peak_memory_bytes is not None]
                    comps_list = [float(r.comparisons) for r in valid if r.comparisons is not None]
                    moves_list = [float(r.data_movements) for r in valid if r.data_movements is not None]

                    med_t, q1_t, q3_t, iqr_t = compute_quartiles(times)
                    med_m, q1_m, q3_m, iqr_m = compute_quartiles(mems)
                    med_c = statistics.median(comps_list) if comps_list else None
                    med_mv = statistics.median(moves_list) if moves_list else None
                    c_per_elem = (
                        round(med_c / dataset.size, 4)
                        if (med_c is not None and dataset.size > 0)
                        else None
                    )

                    final_status = active_status[spec.key]
                    if cancelled and len(valid) < cfg.repetitions and final_status == RUN_OK:
                        final_status = STATUS_INCOMPLETE

                    aggregates.append(
                        AggregateRecord(
                            experiment_id=experiment_id,
                            dataset_id=dataset.dataset_id,
                            dataset_label=dataset.label,
                            generator_name=dataset.profile.generator_name,
                            size=dataset.size,
                            task=task,
                            target_mode=target_mode,
                            algorithm=spec.key,
                            algorithm_name=spec.name,
                            owner=spec.owner,
                            variant=variant,
                            status=final_status,
                            valid_runs=len(valid),
                            failed_runs=len(failed),
                            median_time_ns=med_t,
                            q1_time_ns=q1_t,
                            q3_time_ns=q3_t,
                            iqr_time_ns=iqr_t,
                            median_memory_bytes=med_m,
                            q1_memory_bytes=q1_m,
                            q3_memory_bytes=q3_m,
                            iqr_memory_bytes=iqr_m,
                            median_comparisons=med_c,
                            comparisons_per_element=c_per_elem,
                            median_data_movements=med_mv,
                            movement_definition=spec.movement_definition,
                            reason=active_reason[spec.key],
                        )
                    )

            if cancelled:
                break

        final_exp_status = STATUS_INCOMPLETE if cancelled else STATUS_COMPLETE
        if cancelled:
            status_detail = (
                f"Cancelled after {completed_runs}/{planned_runs} measured runs; "
                "partial results are explicitly labelled incomplete."
            )

        return ExperimentResult(
            experiment_id=experiment_id,
            task=task,
            status=final_exp_status,
            status_detail=status_detail,
            started_at=started_at,
            finished_at=utc_now_iso(),
            environment=capture_environment(cfg),
            config=cfg,
            constraints=cons,
            datasets=[d.profile for d in datasets],
            raw_runs=raw_runs,
            aggregates=aggregates,
            defects=defects,
            stability_checks=stability_checks,
            planned_runs=planned_runs,
            completed_runs=completed_runs,
        )
