from __future__ import annotations

from dataclasses import dataclass, field, replace
import math
import statistics
import time
from typing import Any, Callable, Sequence

from team_workbench.benchmark import verify_search_output, verify_sort_output
from team_workbench.controller import WorkbenchController
from team_workbench.datasets import (
    DIST_ALREADY_SORTED,
    DIST_BOUNDED_RANGE,
    DIST_REVERSE_SORTED,
    DIST_UNIFORM_RANDOM,
    build_search_target,
    generate_dataset,
)
from team_workbench.instrumentation import measure_operations
from team_workbench.models import (
    RUN_OK,
    RUN_SKIPPED,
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
)
from team_workbench.registry import check_eligibility

ProgressCallback = Callable[[int, int, str], None]
CancelCheck = Callable[[], bool]

GROWTH_POINTS = 10
GROWTH_MINIMUM_SIZE = 2
TIME_LIMIT_DEFAULT = 10.0
MAIN_BUDGET_FACTOR = 6.0
MAIN_MINIMUM_REPETITIONS = 3
MEMORY_TRACE_COST = 4.0
OPERATION_COUNT_COST = 5.0
FAST_RUN_SECONDS = 0.05
MEDIUM_RUN_SECONDS = 0.5
SAMPLE_LISTS = 8
SAMPLE_BUDGET_SECONDS = 1.5
PROGRESS_SCALE = 1000
SEED_INDEPENDENT = (DIST_ALREADY_SORTED, DIST_REVERSE_SORTED)
UNLIMITED_SIZE = 2**62

METRIC_TIME = "time"
METRIC_COMPARISONS = "comparisons"
METRIC_MOVEMENTS = "movements"
GROWTH_METRIC_KEYS = (METRIC_TIME, METRIC_COMPARISONS, METRIC_MOVEMENTS)

PHASE_LADDER = (0.0, 0.74)
PHASE_SAMPLES = (0.74, 0.79)
PHASE_ZOONA = (0.79, 1.0)
MAIN_STEP_WEIGHT = 4.0

ZOONA_OWN_LIST = "your_list"
ZOONA_RULE_NAMES = {"insertion_sort": "insertion", "counting_sort": "counting"}
ZOONA_RULE_KEYS = {rule: key for key, rule in ZOONA_RULE_NAMES.items()}
ZOONA_RANGE_KEYS = (100, 1_000, 10_000, 100_000)
ZOONA_TEST_REPEATS = 3
ZOONA_TEST_LIST_SIZE = 400
ZOONA_SUITE_KEYS = {
    "insertion (Mahmoud)": "insertion_sort",
    "counting (Husna)": "counting_sort",
    "introsort (Kerem)": "introsort",
    "timsort (Kerem)": "timsort",
}
ZOONA_SUITE_DOUBLING = (
    ("doubling_insertion_mahmoud", "insertion_sort", 150, 300),
    ("doubling_counting_husna", "counting_sort", 500, 1_000),
)


@dataclass(frozen=True)
class GrowthClass:
    """A Big-O family: the colour and reference curve shared by its algorithms."""

    key: str
    label: str
    short: str
    slot: int
    order: int


# Slots follow the validated order O(1), O(log n), O(n), O(n log n), O(n^2), O(2^n):
# every neighbouring pair of curves stays distinguishable, also with colour-blind vision.
CONSTANT = GrowthClass("constant", "O(1)", "O(1)", 4, 0)
LOGARITHMIC = GrowthClass("logarithmic", "O(log n)", "O(log n)", 3, 1)
LINEAR = GrowthClass("linear", "O(n) and O(n + k)", "O(n)", 2, 2)
LINEARITHMIC = GrowthClass("linearithmic", "O(n log n)", "O(n log n)", 0, 3)
QUADRATIC = GrowthClass("quadratic", "O(n²)", "O(n²)", 1, 4)
EXPONENTIAL = GrowthClass("exponential", "O(2ⁿ)", "O(2ⁿ)", 6, 5)
THEORY_CLASSES = (CONSTANT, LOGARITHMIC, LINEAR, LINEARITHMIC, QUADRATIC, EXPONENTIAL)


def growth_class(spec: AlgorithmSpec) -> GrowthClass:
    text = spec.average_time.lower()
    if "n^2" in text:
        return QUADRATIC
    if "n log" in text:
        return LINEARITHMIC
    if "log" in text:
        return LOGARITHMIC
    return LINEAR


def class_cost(cls: GrowthClass, size: float) -> float:
    """Operations the class predicts for n elements, without constant factors."""
    n = float(size)
    if cls is CONSTANT:
        return 1.0
    if cls is LOGARITHMIC:
        return math.log2(n) if n > 0 else 0.0
    if cls is LINEARITHMIC:
        return n * math.log2(n) if n > 0 else 0.0
    if cls is QUADRATIC:
        return n * n
    if cls is EXPONENTIAL:
        return 2.0**n if n < 1000 else math.inf
    return n


def theoretical_cost(cls: GrowthClass, size: float) -> float:
    return class_cost(cls, max(2.0, float(size)))


def expected_ratio(cls: GrowthClass, small: int, large: int) -> float | None:
    """How much the class predicts the cost grows from `small` to `large` elements."""
    if small < 2 or large <= small:
        return None
    return theoretical_cost(cls, large) / theoretical_cost(cls, small)


def fitted_exponent(points: Sequence[tuple[float, float]]) -> float | None:
    """Least-squares slope of log(value) against log(size)."""
    usable = [(math.log(x), math.log(y)) for x, y in points if x > 0 and y > 0]
    if len(usable) < 2:
        return None
    mean_x = sum(x for x, _ in usable) / len(usable)
    mean_y = sum(y for _, y in usable) / len(usable)
    spread = sum((x - mean_x) ** 2 for x, _ in usable)
    if spread == 0:
        return None
    return sum((x - mean_x) * (y - mean_y) for x, y in usable) / spread


def growth_sizes(size: int) -> list[int]:
    """Evenly spaced list sizes that end at the chosen one: n/10, 2n/10, ..., n.

    Even spacing makes the measured lines take the shape of the textbook curves.
    """
    sizes = {
        max(GROWTH_MINIMUM_SIZE, round(size * step / GROWTH_POINTS))
        for step in range(1, GROWTH_POINTS + 1)
    }
    return sorted(candidate for candidate in sizes | {size} if candidate <= size)


def duration_text(seconds: float) -> str:
    if seconds < 1:
        return f"{seconds * 1000:.0f} ms"
    if seconds < 90:
        return f"{seconds:.0f} s"
    if seconds < 5400:
        return f"{seconds / 60:.0f} min"
    if seconds < 172_800:
        return f"{seconds / 3600:.1f} h"
    return f"{seconds / 86_400:.0f} days"


@dataclass(frozen=True)
class GrowthPoint:
    size: int
    value: float
    estimated: bool = False


@dataclass
class GrowthSeries:
    """What one algorithm cost at each list size."""

    algorithm: str
    variant: str = VARIANT_STANDARD
    points: dict[str, list[GrowthPoint]] = field(
        default_factory=lambda: {key: [] for key in GROWTH_METRIC_KEYS}
    )
    note: str = ""
    stopped: bool = False

    def add(self, metric: str, size: int, value: float | None) -> None:
        if value is None:
            return
        self.points[metric] = [point for point in self.points[metric] if point.size != size]
        self.points[metric].append(GrowthPoint(size, float(value)))
        self.points[metric].sort(key=lambda point: point.size)

    def measured(self, metric: str) -> list[GrowthPoint]:
        return [point for point in self.points[metric] if not point.estimated]


@dataclass
class GrowthStudy:
    sizes: tuple[int, ...]
    main_size: int
    limit_seconds: float | None
    series: dict[str, GrowthSeries] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def points(self, algorithm: str, metric: str) -> list[GrowthPoint]:
        entry = self.series.get(algorithm)
        return list(entry.points[metric]) if entry is not None else []


def extrapolate(points: Sequence[GrowthPoint], cls: GrowthClass, size: int) -> float:
    """Continue the measured trend to a larger list.

    With two measured sizes the last log-log slope is continued; with one, the
    algorithm's Big-O class supplies the growth.
    """
    last = points[-1]
    if last.value <= 0:
        return 0.0
    if len(points) >= 2:
        previous = points[-2]
        if previous.value > 0 and last.size > previous.size:
            slope = math.log(last.value / previous.value) / math.log(last.size / previous.size)
            return last.value * (size / last.size) ** max(0.0, slope)
    return last.value * theoretical_cost(cls, size) / theoretical_cost(cls, last.size)


def fill_estimates(
    study: GrowthStudy, classes: dict[str, GrowthClass], sizes: Sequence[int] | None = None
) -> None:
    """Add an estimated point for every size above the last one that was run.

    `sizes` limits the estimates to the sizes the study reached before it was cancelled.
    """
    reached = study.sizes if sizes is None else tuple(sizes)
    for algorithm, entry in study.series.items():
        if entry.stopped:
            continue
        for metric in GROWTH_METRIC_KEYS:
            measured = entry.measured(metric)
            if not measured:
                continue
            estimates = [
                GrowthPoint(size, extrapolate(measured, classes[algorithm], size), True)
                for size in reached
                if size > measured[-1].size
            ]
            entry.points[metric] = measured + estimates


@dataclass(frozen=True)
class AnalysisRequest:
    task: str
    dataset: Dataset
    distribution: str
    seed: int
    algorithm_keys: tuple[str, ...]
    target_mode: str
    config: ExperimentConfig
    constraints: Constraints
    time_limit_seconds: float | None = TIME_LIMIT_DEFAULT


def _phase(on_progress: ProgressCallback | None, span: tuple[float, float]) -> ProgressCallback:
    start, end = span

    def report(done: int, total: int, message: str) -> None:
        if on_progress is None:
            return
        share = (done / total) if total > 0 else 1.0
        position = start + (end - start) * max(0.0, min(1.0, share))
        on_progress(int(round(position * PROGRESS_SCALE)), PROGRESS_SCALE, message)

    return report


def _dataset_for(request: AnalysisRequest, size: int) -> Dataset:
    if size == request.dataset.size:
        return request.dataset
    return generate_dataset(request.distribution, size, seed=request.seed)


class _Ladder:
    """Runs every algorithm at every list size up to the chosen one, smallest first.

    A run cannot be interrupted once it has started, so each one is predicted from
    the sizes already measured and is only started when the prediction fits the
    time limit. The sizes that were not run are estimated afterwards.
    """

    def __init__(
        self,
        controller: WorkbenchController,
        request: AnalysisRequest,
        on_progress: ProgressCallback | None,
        should_cancel: CancelCheck,
    ) -> None:
        self.controller = controller
        self.request = request
        self.on_progress = on_progress
        self.should_cancel = should_cancel
        self.specs = [controller.registry.get(key) for key in request.algorithm_keys]
        self.classes = {spec.key: growth_class(spec) for spec in self.specs}
        self.study = GrowthStudy(
            sizes=tuple(growth_sizes(request.dataset.size)),
            main_size=request.dataset.size,
            limit_seconds=request.time_limit_seconds,
            series={spec.key: GrowthSeries(spec.key) for spec in self.specs},
        )
        self.run_seconds: dict[str, list[tuple[int, float]]] = {spec.key: [] for spec in self.specs}
        self.count_seconds: dict[str, list[tuple[int, float]]] = {spec.key: [] for spec in self.specs}
        self.timing = replace(request.config, run_timeout_seconds=None)
        self.workflow: dict[str, Any] | None = None
        weights = [self._weight(size) for size in self.study.sizes]
        self._spans: list[tuple[float, float]] = []
        total, position = sum(weights), 0.0
        for weight in weights:
            self._spans.append((position / total, (position + weight) / total))
            position += weight

    def _weight(self, size: int) -> float:
        weight = (size / max(1, self.study.main_size)) ** 1.3
        return weight + (MAIN_STEP_WEIGHT if size == self.study.main_size else 0.0)

    def _report(self, index: int, share: float, message: str) -> None:
        if self.on_progress is None:
            return
        start, end = self._spans[index]
        position = start + (end - start) * max(0.0, min(1.0, share))
        self.on_progress(int(round(position * PROGRESS_SCALE)), PROGRESS_SCALE, message)

    def _prediction_class(self, key: str) -> GrowthClass:
        cls = self.classes[key]
        if self.study.series[key].variant == VARIANT_WITH_SORTING_COST and cls.order < LINEARITHMIC.order:
            return LINEARITHMIC
        return cls

    def _predict(self, history: Sequence[tuple[int, float]], key: str, size: int) -> float | None:
        """Seconds one run at `size` should take, judged from the runs so far."""
        if not history:
            return None
        cls = self._prediction_class(key)
        last_size, last_seconds = history[-1]
        ratio = theoretical_cost(cls, size) / theoretical_cost(cls, last_size)
        if len(history) >= 2:
            previous_size, previous_seconds = history[-2]
            if previous_seconds > 0 and last_seconds > 0 and last_size > previous_size:
                slope = math.log(last_seconds / previous_seconds) / math.log(last_size / previous_size)
                ratio = max(ratio, (size / last_size) ** slope)
        return last_seconds * ratio

    def _fits(self, seconds: float | None) -> bool:
        limit = self.request.time_limit_seconds
        return limit is None or seconds is None or seconds <= limit

    def _skip_note(self, spec: AlgorithmSpec, size: int, seconds: float) -> str:
        limit = self.request.time_limit_seconds or 0.0
        return (
            f"{spec.name} was not run at n = {size:,}: one run would take about "
            f"{duration_text(seconds)}, longer than the {duration_text(limit)} limit."
        )

    def run(self) -> None:
        reached: list[int] = []
        for index, size in enumerate(self.study.sizes):
            if self.should_cancel():
                break
            if size == self.study.main_size:
                self._run_main(index)
            else:
                self._run_light(index, size)
            if not self.should_cancel():
                reached.append(size)
        if self.workflow is None:
            self._run_main(self.study.sizes.index(self.study.main_size), cancelled=True)
        fill_estimates(self.study, self.classes, reached)

    # ------------------------------------------------------------------
    # The chosen list: the full protocol of the benchmark engine
    # ------------------------------------------------------------------
    def _run_main(self, index: int, cancelled: bool = False) -> None:
        request = self.request
        size = self.study.main_size
        included: list[str] = []
        skipped: dict[str, float] = {}
        cost = 0.0
        for spec in self.specs:
            predicted = self._predict(self.run_seconds[spec.key], spec.key, size)
            if self._fits(predicted):
                included.append(spec.key)
                cost += predicted or 0.0
            else:
                assert predicted is not None
                skipped[spec.key] = predicted

        config = replace(
            request.config, non_scalable_size_limit=UNLIMITED_SIZE, run_timeout_seconds=None
        )
        limit = request.time_limit_seconds
        if limit is not None and cost > 0:
            per_repetition = cost * (1.0 + (MEMORY_TRACE_COST if config.measure_memory else 0.0))
            affordable = int(MAIN_BUDGET_FACTOR * limit / per_repetition)
            repetitions = max(
                min(MAIN_MINIMUM_REPETITIONS, config.repetitions),
                min(config.repetitions, affordable),
            )
            warmups = config.warmup_runs if per_repetition <= 1.0 else 0
            if repetitions < config.repetitions:
                self.study.notes.append(
                    f"At n = {size:,} one repetition of every algorithm takes about "
                    f"{duration_text(per_repetition)}, so {repetitions} repetitions were measured "
                    f"instead of {config.repetitions}."
                )
            config = replace(config, repetitions=repetitions, warmup_runs=warmups)

        def progress(done: int, total: int, message: str) -> None:
            self._report(index, (done / total) if total else 1.0, message)

        self.workflow = self.controller.run_workflow(
            task=request.task,
            datasets=[request.dataset],
            algorithm_keys=included,
            search_target_modes=(request.target_mode,),
            config=config,
            constraints=request.constraints,
            output_dir=None,
            on_progress=progress,
            should_cancel=(lambda: True) if cancelled else self.should_cancel,
        )
        result: ExperimentResult = self.workflow["experiment"]
        for aggregate in result.aggregates:
            entry = self.study.series[aggregate.algorithm]
            entry.variant = aggregate.variant
            if aggregate.status != RUN_OK or aggregate.median_time_ns is None:
                if not cancelled and not self.should_cancel():
                    entry.note = aggregate.reason or aggregate.status.replace("_", " ")
                    entry.stopped = True
                continue
            entry.add(METRIC_TIME, size, aggregate.median_time_ns)
            entry.add(METRIC_COMPARISONS, size, aggregate.median_comparisons)
            entry.add(METRIC_MOVEMENTS, size, aggregate.median_data_movements)
            self.run_seconds[aggregate.algorithm].append((size, aggregate.median_time_ns / 1e9))
        target_mode = self.request.target_mode if self.request.task == TASK_SEARCHING else ""
        for key, predicted in skipped.items():
            spec = self.controller.registry.get(key)
            note = self._skip_note(spec, size, predicted)
            self.study.series[key].note = note
            result.aggregates.append(self._skipped_aggregate(result, spec, target_mode, note))

    def _skipped_aggregate(
        self, result: ExperimentResult, spec: AlgorithmSpec, target_mode: str, note: str
    ) -> AggregateRecord:
        dataset = self.request.dataset
        return AggregateRecord(
            experiment_id=result.experiment_id,
            dataset_id=dataset.dataset_id,
            dataset_label=dataset.label,
            generator_name=dataset.profile.generator_name,
            size=dataset.size,
            task=self.request.task,
            target_mode=target_mode,
            algorithm=spec.key,
            algorithm_name=spec.name,
            owner=spec.owner,
            variant=VARIANT_STANDARD,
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
            reason=note,
        )

    # ------------------------------------------------------------------
    # The other sizes: a short measurement for the growth chart
    # ------------------------------------------------------------------
    def _run_light(self, index: int, size: int) -> None:
        request = self.request
        engine = self.controller.engine
        self._report(index, 0.0, f"Preparing the list with n = {size:,}")
        dataset = _dataset_for(request, size)
        target = None
        if request.task == TASK_SEARCHING:
            target = build_search_target(dataset, request.target_mode, seed=request.config.order_seed)
        sorted_values: list[Any] | None = None

        for position, spec in enumerate(self.specs):
            if self.should_cancel():
                return
            entry = self.study.series[spec.key]
            if entry.stopped:
                continue
            eligibility = check_eligibility(
                spec, dataset.features, request.constraints, enforce_preferences=False
            )
            if not eligibility.eligible:
                entry.note = "; ".join(eligibility.reasons)
                entry.stopped = True
                continue
            entry.variant = eligibility.variant
            predicted = self._predict(self.run_seconds[spec.key], spec.key, size)
            if not self._fits(predicted):
                assert predicted is not None
                if not entry.note:
                    entry.note = self._skip_note(spec, size, predicted)
                continue
            self._report(index, position / len(self.specs), f"n = {size:,}  |  {spec.name}")

            with_sorting = eligibility.variant == VARIANT_WITH_SORTING_COST
            if sorted_values is None and (request.task == TASK_SORTING or with_sorting):
                sorted_values = sorted(dataset.values)

            expected = predicted or 0.0
            repetitions = 5 if expected < FAST_RUN_SECONDS else 3 if expected < MEDIUM_RUN_SECONDS else 1
            if expected < FAST_RUN_SECONDS:
                engine._run_timed_once(spec, dataset.fresh_copy(), target, eligibility.variant, self.timing)
            samples: list[int] = []
            failure = ""
            for repetition in range(repetitions):
                status, elapsed_ns, output, detail = engine._run_timed_once(
                    spec, dataset.fresh_copy(), target, eligibility.variant, self.timing
                )
                if status != RUN_OK or elapsed_ns is None:
                    failure = detail or status
                    break
                if repetition == 0:
                    if request.task == TASK_SORTING:
                        failure = verify_sort_output(output, sorted_values or [])
                    else:
                        assert target is not None
                        failure = verify_search_output(
                            output,
                            dataset.values,
                            target,
                            sorted_copy=sorted_values if with_sorting else None,
                        )
                    if failure:
                        break
                samples.append(elapsed_ns)
                if self.should_cancel():
                    break
            if failure or not samples:
                if failure:
                    entry.note = f"{spec.name} failed at n = {size:,}: {failure}"
                    entry.stopped = True
                continue
            median_ns = statistics.median(samples)
            entry.add(METRIC_TIME, size, median_ns)
            self.run_seconds[spec.key].append((size, median_ns / 1e9))

            if not request.config.measure_operations:
                continue
            counting = self._predict(self.count_seconds[spec.key], spec.key, size)
            if counting is None:
                counting = OPERATION_COUNT_COST * median_ns / 1e9
            if not self._fits(counting):
                continue
            started = time.perf_counter()
            try:
                counts = measure_operations(
                    spec,
                    dataset.values,
                    target=target.value if target is not None else None,
                    include_sorting_before_search=with_sorting,
                )
            except Exception:
                continue
            self.count_seconds[spec.key].append((size, time.perf_counter() - started))
            entry.add(METRIC_COMPARISONS, size, counts.comparisons)
            entry.add(METRIC_MOVEMENTS, size, counts.data_movements)


def sample_operation_counts(
    controller: WorkbenchController,
    request: AnalysisRequest,
    result: ExperimentResult,
    on_progress: ProgressCallback | None,
    should_cancel: CancelCheck,
) -> dict[str, dict[str, list[int]]]:
    """Count comparisons and movements on more lists of the same type.

    The benchmark counts operations once per list because the count is the same in
    every repetition. Counting on independently seeded lists shows how much the
    count depends on the particular list. Algorithms whose count would take longer
    than the sampling budget keep their single count.
    """
    samples: dict[str, dict[str, list[int]]] = {}
    measured = [
        aggregate
        for aggregate in result.aggregates
        if aggregate.status == RUN_OK and aggregate.dataset_id == request.dataset.dataset_id
    ]
    for aggregate in measured:
        entry = samples.setdefault(aggregate.algorithm, {"comparisons": [], "movements": []})
        if aggregate.median_comparisons is not None:
            entry["comparisons"].append(int(aggregate.median_comparisons))
        if aggregate.median_data_movements is not None:
            entry["movements"].append(int(aggregate.median_data_movements))

    if request.distribution in SEED_INDEPENDENT:
        return samples

    extras: list[Dataset] = []
    for position, aggregate in enumerate(measured, 1):
        spec = controller.registry.get(aggregate.algorithm)
        entry = samples[aggregate.algorithm]
        if not entry["comparisons"] and not entry["movements"]:
            continue
        one_count = OPERATION_COUNT_COST * (aggregate.median_time_ns or 0.0) / 1e9
        if one_count > SAMPLE_BUDGET_SECONDS:
            continue
        if on_progress is not None:
            on_progress(position, len(measured), f"Counting operations on more lists | {spec.name}")
        spent = 0.0
        for offset in range(1, SAMPLE_LISTS):
            if should_cancel():
                return samples
            if len(extras) < offset:
                extras.append(
                    generate_dataset(request.distribution, request.dataset.size, seed=request.seed + offset)
                )
            dataset = extras[offset - 1]
            started = time.perf_counter()
            target = None
            if request.task == TASK_SEARCHING:
                target = build_search_target(
                    dataset, request.target_mode, seed=request.config.order_seed
                ).value
            try:
                counts = measure_operations(
                    spec,
                    dataset.values,
                    target=target,
                    include_sorting_before_search=aggregate.variant == VARIANT_WITH_SORTING_COST,
                )
            except Exception:
                break
            if counts.comparisons is not None and entry["comparisons"]:
                entry["comparisons"].append(int(counts.comparisons))
            if counts.data_movements is not None and entry["movements"]:
                entry["movements"].append(int(counts.data_movements))
            spent += time.perf_counter() - started
            if spent > SAMPLE_BUDGET_SECONDS:
                break
    return samples


@dataclass(frozen=True)
class ZoonaDoubling:
    algorithm: str
    small: int
    large: int
    ratio: float
    expected: float | None
    with_sorting: bool = False


@dataclass
class ZoonaStudy:
    """What Zoona's methods returned, keyed by registry algorithm key."""

    task: str
    size: int | None
    lists: dict[str, str] = field(default_factory=dict)
    features: dict[str, tuple[int, int]] = field(default_factory=dict)
    labels: dict[str, str] = field(default_factory=dict)
    compare: dict[str, dict[str, float]] = field(default_factory=dict)
    benchmark: dict[str, dict[str, Any]] = field(default_factory=dict)
    doubling: list[ZoonaDoubling] = field(default_factory=list)
    ranges: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    range_size: int | None = None
    evaluation: dict[str, Any] = field(default_factory=lambda: {"rows": [], "accuracy": None})
    notes: list[str] = field(default_factory=list)

    def algorithms(self) -> list[str]:
        seen: dict[str, None] = {}
        for times in self.compare.values():
            for key in times:
                seen.setdefault(key, None)
        return list(seen)


def zoona_test_datasets(seed: int) -> dict[str, Dataset]:
    """The four fixed lists of the team's Zoona suite (WorkbenchController.run_zoona_suite)."""
    size = ZOONA_TEST_LIST_SIZE
    return {
        "small_n20": generate_dataset(DIST_UNIFORM_RANDOM, 20, seed=seed, low=0, high=500),
        "bounded_k500": generate_dataset(DIST_BOUNDED_RANGE, size, seed=seed + 1, bounded_max=500),
        "wide_k50000": generate_dataset(DIST_UNIFORM_RANDOM, size, seed=seed + 2, low=0, high=50_000),
        "sorted_n400": generate_dataset(DIST_ALREADY_SORTED, size, seed=seed + 3),
    }


def zoona_study_from_suite(suite: dict[str, Any]) -> ZoonaStudy:
    """Present the result of WorkbenchController.run_zoona_suite as a ZoonaStudy."""
    study = ZoonaStudy(task=TASK_SORTING, size=None)
    for name, times in suite["compare_times"].items():
        study.lists[name] = name.replace("_", " ")
        study.compare[name] = {ZOONA_SUITE_KEYS.get(label, label): value for label, value in times.items()}
    for entry, algorithm, small, large in ZOONA_SUITE_DOUBLING:
        if entry in suite:
            study.doubling.append(
                ZoonaDoubling(algorithm, small, large, suite[entry]["ratio"], suite[entry]["expected"])
            )
    study.ranges = {"counting_sort": list(suite.get("range_sensitivity_husna", []))}
    study.range_size = ZOONA_TEST_LIST_SIZE
    study.evaluation = suite["recommender_eval"]
    return study


def _zoona_repeats(seconds: float) -> int | None:
    """Zoona's own default (seven) for fast calls, fewer when one call is slow."""
    if seconds <= FAST_RUN_SECONDS:
        return None
    return ZOONA_TEST_REPEATS if seconds <= MEDIUM_RUN_SECONDS else 1


def _zoona_callable(
    spec: AlgorithmSpec, variant: str, targets: dict[int, Any]
) -> Callable[[Any], Any]:
    """Zoona's methods call fn(data); a search also needs the target of that list."""
    function = spec.callable_fn
    if spec.task == TASK_SORTING:
        return function
    if variant == VARIANT_WITH_SORTING_COST:
        return lambda data: function(sorted(data), targets[id(data)])
    return lambda data: function(data, targets[id(data)])


def _merge_evaluations(parts: Sequence[dict[str, Any]]) -> dict[str, Any]:
    rows = [row for part in parts for row in part["rows"]]
    judged = [row["agrees"] for row in rows if row["agrees"] is not None]
    return {"rows": rows, "accuracy": sum(judged) / len(judged) if judged else None}


def _names(labels: Sequence[str]) -> str:
    return ", ".join(dict.fromkeys(labels))


def run_zoona_methods(
    controller: WorkbenchController,
    request: AnalysisRequest,
    result: ExperimentResult,
    on_progress: ProgressCallback | None,
    should_cancel: CancelCheck,
) -> ZoonaStudy | None:
    """Call every analysis method of Zoona for every selected algorithm.

    On the chosen list: compare_times, benchmark (time and peak memory) and
    doubling_check for each algorithm that was measured on it. range_sensitivity
    runs each of those on lists of the same size with four key ranges.
    compare_times and recommender_eval also run every selected algorithm on her
    four fixed test lists. An algorithm is left out of a list it cannot be run on
    (over the time limit on the chosen list, or not eligible for that list).
    """
    zoona = controller.zoona
    registry = controller.registry
    dataset = request.dataset
    sorting = request.task == TASK_SORTING
    seed = request.config.order_seed
    limit = request.time_limit_seconds
    study = ZoonaStudy(task=request.task, size=dataset.size)
    targets: dict[int, Any] = {}

    def as_list(source: Dataset) -> list[Any]:
        values = source.fresh_copy()
        if not sorting:
            targets[id(values)] = build_search_target(source, request.target_mode, seed=seed).value
        return values

    values = as_list(dataset)
    half_size = dataset.size // 2
    half = as_list(_dataset_for(request, half_size)) if half_size >= 2 else None

    selected = [registry.get(key) for key in dict.fromkeys(request.algorithm_keys)]
    variants: dict[str, str] = {}
    functions: dict[str, Callable[[Any], Any]] = {}
    for spec in selected:
        variants[spec.key] = check_eligibility(
            spec, dataset.features, request.constraints, enforce_preferences=False
        ).variant
        functions[spec.key] = _zoona_callable(spec, variants[spec.key], targets)
        study.labels[spec.key] = spec.name + (
            " + sort" if variants[spec.key] == VARIANT_WITH_SORTING_COST else ""
        )

    def usable_on(source: Dataset) -> dict[str, Callable[[Any], Any]]:
        """The selected algorithms that may run on another list, measured the same way."""
        usable: dict[str, Callable[[Any], Any]] = {}
        for spec in selected:
            outcome = check_eligibility(
                spec, source.features, request.constraints, enforce_preferences=False
            )
            sorts_first = variants[spec.key] == VARIANT_WITH_SORTING_COST
            if sorts_first or (outcome.eligible and outcome.variant == VARIANT_STANDARD):
                usable[spec.key] = functions[spec.key]
        return usable

    seconds_of: dict[str, float] = {}
    for aggregate in result.aggregates:
        if (
            aggregate.dataset_id == dataset.dataset_id
            and aggregate.status == RUN_OK
            and aggregate.median_time_ns is not None
            and aggregate.algorithm in functions
        ):
            seconds_of.setdefault(aggregate.algorithm, aggregate.median_time_ns / 1e9)
    measured = [spec for spec in selected if spec.key in seconds_of]
    left_out = [study.labels[spec.key] for spec in selected if spec.key not in seconds_of]
    if left_out:
        study.notes.append(
            f"Not run on your list (n = {dataset.size:,}), so Zoona's methods leave them out there: "
            + _names(left_out)
            + "."
        )

    def traced_too_slow(spec: AlgorithmSpec) -> bool:
        return limit is not None and seconds_of[spec.key] * MEMORY_TRACE_COST > limit

    steps = 4 * len(measured) + 2
    done = 0

    def advance(message: str) -> bool:
        nonlocal done
        if on_progress is not None:
            on_progress(done, steps, message)
        done += 1
        return should_cancel()

    study.lists[ZOONA_OWN_LIST] = f"Your list (n = {dataset.size:,})"
    study.compare[ZOONA_OWN_LIST] = {}
    if dataset.features.is_all_int:
        study.features[ZOONA_OWN_LIST] = zoona.features(values)

    for spec in measured:
        if advance(f"Zoona.compare_times()  |  {spec.name}"):
            return None
        times = zoona.compare_times(
            {ZOONA_OWN_LIST: values},
            algorithms={spec.key: functions[spec.key]},
            repeats=_zoona_repeats(seconds_of[spec.key]),
        )
        study.compare[ZOONA_OWN_LIST].update(times[ZOONA_OWN_LIST])

    untraced: list[str] = []
    for spec in measured:
        if advance(f"Zoona.benchmark()  |  {spec.name}"):
            return None
        if traced_too_slow(spec):
            untraced.append(study.labels[spec.key])
            continue
        rows = zoona.benchmark(
            functions[spec.key], {ZOONA_OWN_LIST: values}, repeats=_zoona_repeats(seconds_of[spec.key])
        )
        study.benchmark[spec.key] = rows[0]

    for spec in measured:
        if advance(f"Zoona.doubling_check()  |  {spec.name}"):
            return None
        if half is None:
            continue
        cls = growth_class(spec)
        sorts_first = variants[spec.key] == VARIANT_WITH_SORTING_COST
        if sorts_first and cls.order < LINEARITHMIC.order:
            cls = LINEARITHMIC
        expected = expected_ratio(cls, half_size, dataset.size)
        outcome = zoona.doubling_check(
            functions[spec.key],
            half,
            values,
            expected=expected if expected is not None else 1.0,
            repeats=_zoona_repeats(seconds_of[spec.key]),
        )
        study.doubling.append(
            ZoonaDoubling(spec.key, half_size, dataset.size, outcome["ratio"], expected, sorts_first)
        )
    if half is None:
        study.notes.append("Zoona.doubling_check() needs a list of at least four elements.")

    range_sources: dict[int, Dataset] = {}
    range_lists: dict[int, list[Any]] = {}
    range_usable: dict[int, dict[str, Callable[[Any], Any]]] = {}
    unsuited: list[str] = []
    for spec in measured:
        if advance(f"Zoona.range_sensitivity()  |  {spec.name}"):
            return None
        if traced_too_slow(spec):
            continue
        if not range_sources:
            for keys in ZOONA_RANGE_KEYS:
                range_sources[keys] = generate_dataset(
                    DIST_BOUNDED_RANGE, dataset.size, seed=request.seed, bounded_max=keys - 1
                )
                range_lists[keys] = as_list(range_sources[keys])
                range_usable[keys] = usable_on(range_sources[keys])
        if not all(spec.key in range_usable[keys] for keys in ZOONA_RANGE_KEYS):
            unsuited.append(study.labels[spec.key])
            continue
        study.ranges[spec.key] = zoona.range_sensitivity(
            functions[spec.key], range_lists, repeats=_zoona_repeats(seconds_of[spec.key])
        )
    study.range_size = dataset.size if study.ranges else None
    if untraced:
        study.notes.append(
            "Zoona.benchmark() and Zoona.range_sensitivity() trace memory, which makes a run several "
            f"times slower; left out because one traced run would exceed {duration_text(limit or 0.0)}: "
            + _names(untraced)
            + "."
        )
    if unsuited:
        study.notes.append(
            "Zoona.range_sensitivity() uses unsorted lists, so it leaves out: " + _names(unsuited) + "."
        )

    if advance("Zoona.compare_times()  |  her four test lists"):
        return None
    tests = zoona_test_datasets(seed)
    test_lists = {name: as_list(source) for name, source in tests.items()}
    test_usable = {name: usable_on(source) for name, source in tests.items()}
    for name, data in test_lists.items():
        study.lists[name] = name.replace("_", " ")
        study.features[name] = zoona.features(data)
        study.compare.update(
            zoona.compare_times({name: data}, algorithms=test_usable[name], repeats=ZOONA_TEST_REPEATS)
        )

    if advance("Zoona.recommender_eval()  |  her rule against the fastest algorithm"):
        return None

    def rule_named(algorithms: dict[str, Callable[[Any], Any]]) -> dict[str, Callable[[Any], Any]]:
        return {ZOONA_RULE_NAMES.get(key, key): function for key, function in algorithms.items()}

    evaluations: list[dict[str, Any]] = []
    if measured and dataset.features.is_all_int:
        evaluations.append(
            zoona.recommender_eval(
                {ZOONA_OWN_LIST: values},
                algorithms=rule_named({spec.key: functions[spec.key] for spec in measured}),
                repeats=_zoona_repeats(max(seconds_of.values())),
            )
        )
    for name, data in test_lists.items():
        if test_usable[name]:
            evaluations.append(
                zoona.recommender_eval(
                    {name: data}, algorithms=rule_named(test_usable[name]), repeats=ZOONA_TEST_REPEATS
                )
            )
    study.evaluation = _merge_evaluations(evaluations)
    if not sorting:
        study.notes.append(
            "Her rule can only answer “insertion”, “counting” or “other”, so recommender_eval() "
            "times the search algorithms but cannot judge the rule against them."
        )
    if on_progress is not None:
        on_progress(steps, steps, "Done")
    return study


def run_analysis(
    controller: WorkbenchController,
    request: AnalysisRequest,
    on_progress: ProgressCallback | None,
    should_cancel: CancelCheck,
) -> dict[str, Any]:
    """Every algorithm up to the chosen list size, then operation sampling and Zoona's methods."""
    ladder = _Ladder(controller, request, _phase(on_progress, PHASE_LADDER), should_cancel)
    ladder.run()
    workflow = ladder.workflow
    assert workflow is not None
    samples: dict[str, dict[str, list[int]]] = {}
    zoona: ZoonaStudy | None = None

    if not should_cancel() and request.config.measure_operations:
        samples = sample_operation_counts(
            controller, request, workflow["experiment"], _phase(on_progress, PHASE_SAMPLES), should_cancel
        )
    if not should_cancel():
        zoona = run_zoona_methods(
            controller, request, workflow["experiment"], _phase(on_progress, PHASE_ZOONA), should_cancel
        )

    return {
        "dataset": request.dataset,
        "workflow": workflow,
        "zoona": zoona,
        "growth": ladder.study,
        "operation_samples": samples,
    }
