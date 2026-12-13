from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Any, Sequence

from team_workbench.benchmark import BenchmarkEngine
from team_workbench.models import (
    MEMORY_LOW,
    RUN_OK,
    TASK_SEARCHING,
    TASK_SORTING,
    VARIANT_WITH_SORTING_COST,
    AggregateRecord,
    AlgorithmSpec,
    Constraints,
    DataFeatures,
    Dataset,
    ExperimentConfig,
    ExperimentResult,
)
from team_workbench.registry import AlgorithmRegistry, check_eligibility

CONFIDENCE_HIGH = "high"
CONFIDENCE_MEDIUM = "medium"
CONFIDENCE_LOW = "low"

MODE_DIRECT_EVIDENCE = "direct_evidence"
MODE_SIMILAR_EVIDENCE = "similar_evidence"
MODE_THEORETICAL = "theoretical_only"


@dataclass(frozen=True)
class ScoreWeights:
    time: float = 0.55
    memory: float = 0.20
    risk: float = 0.15
    penalty: float = 0.10

    def normalized(self) -> ScoreWeights:
        total = self.time + self.memory + self.risk + self.penalty
        if total <= 0:
            raise ValueError("Weights must sum to a positive number.")
        return ScoreWeights(
            time=round(self.time / total, 6),
            memory=round(self.memory / total, 6),
            risk=round(self.risk / total, 6),
            penalty=round(self.penalty / total, 6),
        )

    def as_dict(self) -> dict[str, float]:
        return asdict(self)


def default_weights(memory_preference: str) -> ScoreWeights:
    if memory_preference == MEMORY_LOW:
        return ScoreWeights(time=0.40, memory=0.35, risk=0.15, penalty=0.10).normalized()
    return ScoreWeights(time=0.55, memory=0.20, risk=0.15, penalty=0.10).normalized()


@dataclass(frozen=True)
class ProfileVector:
    """Section 3.6 profile vector recording dataset features & constraints."""

    task: str
    size: int
    sortedness_ratio: float
    run_count: int
    mean_run_length: float
    duplicate_ratio: float
    key_range: int | None
    is_all_int: bool
    is_sorted_ascending: bool
    require_stable: bool
    memory_preference: str
    mutation_permitted: bool
    include_sorting_cost: bool

    @classmethod
    def from_inputs(cls, task: str, features: DataFeatures, constraints: Constraints) -> ProfileVector:
        return cls(
            task=task,
            size=features.size,
            sortedness_ratio=features.sortedness_ratio,
            run_count=features.run_count,
            mean_run_length=features.mean_run_length,
            duplicate_ratio=features.duplicate_ratio,
            key_range=features.key_range,
            is_all_int=features.is_all_int,
            is_sorted_ascending=features.is_sorted_ascending,
            require_stable=constraints.require_stable,
            memory_preference=constraints.memory_preference,
            mutation_permitted=constraints.mutation_permitted,
            include_sorting_cost=constraints.include_sorting_cost,
        )

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CandidateScore:
    rank: int
    algorithm: str
    algorithm_name: str
    owner: str
    variant: str
    score: float
    time_term: float
    memory_term: float
    risk_term: float
    penalty_term: float
    median_time_ns: float | None
    median_memory_bytes: float | None
    relative_time: float | None
    source: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ExcludedAlgorithm:
    algorithm: str
    algorithm_name: str
    reasons: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "algorithm": self.algorithm,
            "algorithm_name": self.algorithm_name,
            "reasons": list(self.reasons),
        }


@dataclass(frozen=True)
class RecommendationResult:
    task: str
    recommended: str | None
    recommended_name: str
    owner: str
    confidence: str
    mode: str
    weights: ScoreWeights
    profile_vector: ProfileVector
    zoona_rule_suggestion: str | None
    ranking: tuple[CandidateScore, ...]
    excluded: tuple[ExcludedAlgorithm, ...]
    explanation: str
    uncertainty_note: str
    explanation_completeness: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "task": self.task,
            "recommended": self.recommended,
            "recommended_name": self.recommended_name,
            "owner": self.owner,
            "confidence": self.confidence,
            "mode": self.mode,
            "weights": self.weights.as_dict(),
            "profile_vector": self.profile_vector.as_dict(),
            "zoona_rule_suggestion": self.zoona_rule_suggestion,
            "ranking": [c.as_dict() for c in self.ranking],
            "excluded": [e.as_dict() for e in self.excluded],
            "explanation": self.explanation,
            "uncertainty_note": self.uncertainty_note,
            "explanation_completeness": self.explanation_completeness,
        }


@dataclass(frozen=True)
class HeldOutEvaluationSummary:
    total_profiles: int
    top1_hits: int
    within_tolerance_hits: int
    constraint_violations: int
    top1_hit_rate: float
    within_tolerance_rate: float
    mean_regret: float
    mean_explanation_completeness: float
    tolerance: float
    rows: list[dict[str, Any]]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _theoretical_cost(spec: AlgorithmSpec, vec: ProfileVector, variant: str) -> float:
    n = max(1, vec.size)
    logn = max(1.0, math.log2(n))
    if spec.task == TASK_SEARCHING:
        if spec.key == "binary_search":
            if variant == VARIANT_WITH_SORTING_COST:
                return n * logn + logn
            return logn
        return n * 0.5

    # Sorting analytical cost approximations
    if spec.key == "timsort":
        if vec.is_sorted_ascending:
            return float(n)
        runs = max(1, vec.run_count)
        return n * (1.0 + math.log2(max(1.0, runs)))
    if spec.key == "insertion_sort":
        if vec.is_sorted_ascending:
            return float(n)
        if vec.sortedness_ratio >= 0.95:
            return n * max(2.0, n * (1.0 - vec.sortedness_ratio))
        return 0.25 * n * n
    if spec.key == "bubble_sort":
        if vec.is_sorted_ascending:
            return float(n)
        return 0.5 * n * n
    if spec.key in ("selection_sort", "cycle_sort"):
        return 0.5 * n * n
    if spec.key == "counting_sort":
        k = vec.key_range if vec.key_range is not None else n
        return float(n + k) * 0.6
    if spec.key == "radix_sort":
        k = max(1, vec.key_range or 1000)
        digits = max(1, int(math.log10(k)) + 1)
        return float(digits * (n + 10)) * 0.8
    if spec.key == "introsort":
        return 1.15 * n * logn
    if spec.key == "quick_sort":
        return 1.05 * n * logn
    if spec.key == "heap_sort":
        return 1.45 * n * logn
    if spec.key in ("merge_sort", "three_way_merge_sort"):
        return 1.30 * n * logn
    return n * logn


def _theoretical_memory_bytes(spec: AlgorithmSpec, vec: ProfileVector) -> float:
    n = max(1, vec.size)
    elem_bytes = 28.0
    if spec.task == TASK_SEARCHING:
        return elem_bytes * 4.0
    if spec.key == "counting_sort":
        k = vec.key_range if vec.key_range is not None else n
        return (n + k) * elem_bytes
    if spec.key == "radix_sort":
        return (2 * n + 10) * elem_bytes
    if spec.in_place:
        if spec.auxiliary_space == "O(log n)":
            return max(1.0, math.log2(n)) * elem_bytes
        return elem_bytes * 8.0
    return n * elem_bytes


def _theoretical_risk(spec: AlgorithmSpec, vec: ProfileVector) -> float:
    n = vec.size
    if spec.task == TASK_SEARCHING:
        return 0.0
    if not spec.scalable:
        if n <= 64:
            return 0.05
        if spec.adaptive and vec.sortedness_ratio >= 0.98:
            return 0.15
        return 0.85
    if spec.key == "quick_sort":
        return 0.25 if vec.duplicate_ratio < 0.5 else 0.10
    if spec.key == "counting_sort":
        ratio = (vec.key_range / max(1, n)) if vec.key_range is not None else 10.0
        return min(0.9, ratio / 20.0)
    return 0.05


def _preference_penalty(spec: AlgorithmSpec, constraints: Constraints) -> float:
    penalty = 0.0
    if spec.task == TASK_SORTING:
        if constraints.memory_preference == MEMORY_LOW and not spec.in_place:
            penalty += 0.5
        if not constraints.mutation_permitted and spec.in_place:
            penalty += 0.25
    return min(1.0, penalty)


def _profile_similarity(a: DataFeatures, b: DataFeatures) -> float:
    size_diff = abs(math.log10(max(1, a.size)) - math.log10(max(1, b.size)))
    size_sim = max(0.0, 1.0 - size_diff / 3.0)
    sort_sim = 1.0 - abs(a.sortedness_ratio - b.sortedness_ratio)
    dup_sim = 1.0 - abs(a.duplicate_ratio - b.duplicate_ratio)
    range_sim = 1.0
    if a.key_range is not None and b.key_range is not None:
        r_diff = abs(math.log10(max(1, a.key_range)) - math.log10(max(1, b.key_range)))
        range_sim = max(0.0, 1.0 - r_diff / 4.0)
    return 0.35 * size_sim + 0.30 * sort_sim + 0.20 * dup_sim + 0.15 * range_sim


class RecommendationEngine:
    """Section 3.6 transparent recommendation engine integrating Zoona's rule-based layer."""

    def __init__(self, registry: AlgorithmRegistry) -> None:
        self.registry = registry

    def _match_evidence(
        self,
        task: str,
        features: DataFeatures,
        evidence_results: Sequence[ExperimentResult],
        dataset_id: str | None = None,
    ) -> tuple[str, dict[tuple[str, str], AggregateRecord], str]:
        """Match direct or most-similar measured profile from calibration/local experiments."""
        if not evidence_results:
            return MODE_THEORETICAL, {}, "no measured evidence supplied"

        profile_index: dict[str, tuple[DataFeatures, str, dict[tuple[str, str], list[AggregateRecord]]]] = {}
        for exp in evidence_results:
            if exp.task != task:
                continue
            ds_map = {d.dataset_id: d for d in exp.datasets}
            for agg in exp.aggregates:
                if agg.status != RUN_OK or agg.median_time_ns is None:
                    continue
                prof = ds_map.get(agg.dataset_id)
                if prof is None:
                    continue
                if agg.dataset_id not in profile_index:
                    profile_index[agg.dataset_id] = (prof.observed_features, prof.label, {})
                profile_index[agg.dataset_id][2].setdefault((agg.algorithm, agg.variant), []).append(agg)

        if not profile_index:
            return MODE_THEORETICAL, {}, "no valid measured runs available for this task"

        def collapse(bucket: dict[tuple[str, str], list[AggregateRecord]]) -> dict[tuple[str, str], AggregateRecord]:
            collapsed: dict[tuple[str, str], AggregateRecord] = {}
            for key, items in bucket.items():
                if len(items) == 1:
                    collapsed[key] = items[0]
                else:
                    # Average across search target modes or repeated experiments
                    avg_t = sum(x.median_time_ns or 0.0 for x in items) / len(items)
                    mems = [x.median_memory_bytes for x in items if x.median_memory_bytes is not None]
                    avg_m = (sum(mems) / len(mems)) if mems else None
                    first = items[0]
                    collapsed[key] = AggregateRecord(
                        experiment_id=first.experiment_id,
                        dataset_id=first.dataset_id,
                        dataset_label=first.dataset_label,
                        generator_name=first.generator_name,
                        size=first.size,
                        task=first.task,
                        target_mode="aggregate",
                        algorithm=first.algorithm,
                        algorithm_name=first.algorithm_name,
                        owner=first.owner,
                        variant=first.variant,
                        status=RUN_OK,
                        valid_runs=sum(x.valid_runs for x in items),
                        failed_runs=sum(x.failed_runs for x in items),
                        median_time_ns=avg_t,
                        q1_time_ns=first.q1_time_ns,
                        q3_time_ns=first.q3_time_ns,
                        iqr_time_ns=first.iqr_time_ns,
                        median_memory_bytes=avg_m,
                        q1_memory_bytes=first.q1_memory_bytes,
                        q3_memory_bytes=first.q3_memory_bytes,
                        iqr_memory_bytes=first.iqr_memory_bytes,
                        median_comparisons=first.median_comparisons,
                        comparisons_per_element=first.comparisons_per_element,
                        median_data_movements=first.median_data_movements,
                        movement_definition=first.movement_definition,
                    )
            return collapsed

        if dataset_id and dataset_id in profile_index:
            _, label, bucket = profile_index[dataset_id]
            return MODE_DIRECT_EVIDENCE, collapse(bucket), f"direct local measurements on '{label}'"

        best_id = None
        best_sim = -1.0
        best_label = ""
        for ds_id, (obs_feat, label, _) in profile_index.items():
            sim = _profile_similarity(features, obs_feat)
            if sim > best_sim:
                best_sim = sim
                best_id = ds_id
                best_label = label

        if best_id is not None and best_sim >= 0.55:
            return (
                MODE_SIMILAR_EVIDENCE,
                collapse(profile_index[best_id][2]),
                f"transferred from similar profile '{best_label}' (similarity={best_sim:.2f})",
            )

        return MODE_THEORETICAL, {}, "no sufficiently similar measured profile (similarity < 0.55)"

    def recommend(
        self,
        *,
        task: str,
        features: DataFeatures,
        constraints: Constraints | None = None,
        evidence: Sequence[ExperimentResult] = (),
        weights: ScoreWeights | None = None,
        dataset_id: str | None = None,
        tolerance: float = 0.25,
    ) -> RecommendationResult:
        cons = constraints or Constraints()
        w = (weights or default_weights(cons.memory_preference)).normalized()
        vec = ProfileVector.from_inputs(task, features, cons)

        # Also query Zoona's rule-based recommender when sorting integer datasets
        zoona_suggestion: str | None = None
        if task == TASK_SORTING and features.is_all_int and features.key_range is not None:
            zoona_suggestion = self.registry.zoona.recommend(features.size, features.key_range)

        # Stage 1: Hard Eligibility Filter (Section 3.6)
        eligible: list[tuple[AlgorithmSpec, str]] = []
        excluded: list[ExcludedAlgorithm] = []
        for spec in self.registry.for_task(task):
            if spec.evaluated_separately:
                excluded.append(
                    ExcludedAlgorithm(
                        spec.key,
                        spec.name,
                        ("Evaluated separately due to interactive ternary feedback model (Section 1.6 & 3.3.1).",),
                    )
                )
                continue
            elig = check_eligibility(spec, features, cons, enforce_preferences=True)
            if elig.eligible:
                eligible.append((spec, elig.variant))
            else:
                excluded.append(ExcludedAlgorithm(spec.key, spec.name, elig.reasons))

        mode, matched_obs, evidence_desc = self._match_evidence(
            task, features, evidence, dataset_id=dataset_id
        )

        # Determine if we have measured evidence for at least one eligible algorithm
        eligible_with_obs = [
            (spec, variant, matched_obs.get((spec.key, variant)))
            for spec, variant in eligible
        ]
        measured_times = [
            obs.median_time_ns
            for _, _, obs in eligible_with_obs
            if obs is not None and obs.median_time_ns is not None
        ]
        use_evidence = mode != MODE_THEORETICAL and len(measured_times) > 0
        if not use_evidence:
            mode = MODE_THEORETICAL

        # Compute time & memory normalization anchors
        if use_evidence:
            best_time = min(measured_times)
            measured_mems = [
                obs.median_memory_bytes
                for _, _, obs in eligible_with_obs
                if obs is not None and obs.median_memory_bytes is not None
            ]
            best_mem = min(measured_mems) if measured_mems else 0.0
        else:
            theo_times = [_theoretical_cost(spec, vec, var) for spec, var in eligible]
            best_time = min(theo_times) if theo_times else 1.0
            theo_mems = [_theoretical_memory_bytes(spec, vec) for spec, _ in eligible]
            best_mem = min(theo_mems) if theo_mems else 1.0

        footprint = max(64.0, features.size * 28.0)
        scored_drafts: list[CandidateScore] = []
        missing_evidence_count = 0

        for spec, variant, obs in eligible_with_obs:
            if use_evidence and obs is not None and obs.median_time_ns is not None:
                t_val = obs.median_time_ns
                time_term = max(0.0, (t_val - best_time) / max(1.0, t_val))
                rel_time = t_val / max(1e-9, best_time)
                m_val = obs.median_memory_bytes
                if m_val is None:
                    mem_term = 0.5
                else:
                    mem_term = max(0.0, (m_val - best_mem) / (m_val + footprint))
                source = mode
            else:
                if use_evidence:
                    missing_evidence_count += 1
                t_est = _theoretical_cost(spec, vec, variant)
                if use_evidence:
                    # Fallback theoretical term when a candidate lacks measured evidence
                    time_term = 0.75
                    rel_time = None
                    t_val = None
                    m_val = None
                    mem_term = 0.5
                else:
                    time_term = max(0.0, (t_est - best_time) / max(1e-9, t_est))
                    rel_time = t_est / max(1e-9, best_time)
                    t_val = None
                    m_est = _theoretical_memory_bytes(spec, vec)
                    m_val = None
                    mem_term = max(0.0, (m_est - best_mem) / (m_est + footprint))
                source = MODE_THEORETICAL

            risk_term = _theoretical_risk(spec, vec)
            pen_term = _preference_penalty(spec, cons)
            total_score = (
                w.time * time_term
                + w.memory * mem_term
                + w.risk * risk_term
                + w.penalty * pen_term
            )

            scored_drafts.append(
                CandidateScore(
                    rank=0,
                    algorithm=spec.key,
                    algorithm_name=spec.name,
                    owner=spec.owner,
                    variant=variant,
                    score=round(total_score, 6),
                    time_term=round(time_term, 6),
                    memory_term=round(mem_term, 6),
                    risk_term=round(risk_term, 6),
                    penalty_term=round(pen_term, 6),
                    median_time_ns=t_val,
                    median_memory_bytes=m_val,
                    relative_time=None if rel_time is None else round(rel_time, 4),
                    source=source,
                )
            )

        scored_drafts.sort(
            key=lambda c: (
                c.score,
                c.relative_time if c.relative_time is not None else float("inf"),
                c.algorithm_name,
            )
        )
        ranking = tuple(
            CandidateScore(
                rank=idx,
                algorithm=c.algorithm,
                algorithm_name=c.algorithm_name,
                owner=c.owner,
                variant=c.variant,
                score=c.score,
                time_term=c.time_term,
                memory_term=c.memory_term,
                risk_term=c.risk_term,
                penalty_term=c.penalty_term,
                median_time_ns=c.median_time_ns,
                median_memory_bytes=c.median_memory_bytes,
                relative_time=c.relative_time,
                source=c.source,
            )
            for idx, c in enumerate(scored_drafts, 1)
        )

        # Confidence & explicit uncertainty reporting (Section 3.6)
        if mode == MODE_THEORETICAL:
            confidence = CONFIDENCE_LOW
            uncertainty_note = (
                "Uncertainty: no local measured evidence was available for this profile; "
                "recommendation relies on theoretical estimates only."
            )
        elif mode == MODE_DIRECT_EVIDENCE and missing_evidence_count == 0:
            confidence = CONFIDENCE_HIGH
            uncertainty_note = ""
        else:
            confidence = CONFIDENCE_MEDIUM
            uncertainty_note = (
                f"Uncertainty: evidence is {evidence_desc}"
                + (
                    f" and {missing_evidence_count} eligible candidate(s) lacked direct measurements."
                    if missing_evidence_count
                    else "."
                )
            )

        if not ranking:
            explanation = (
                "No eligible algorithm could be recommended because all candidates violated "
                "the stated preconditions or constraints."
            )
            completeness = 1.0
            return RecommendationResult(
                task=task,
                recommended=None,
                recommended_name="None",
                owner="",
                confidence=confidence,
                mode=mode,
                weights=w,
                profile_vector=vec,
                zoona_rule_suggestion=zoona_suggestion,
                ranking=ranking,
                excluded=tuple(excluded),
                explanation=explanation,
                uncertainty_note=uncertainty_note,
                explanation_completeness=completeness,
            )

        top = ranking[0]
        top_spec = self.registry.get(top.algorithm)
        reasons: list[str] = []
        if task == TASK_SORTING:
            if top_spec.adaptive and features.mean_run_length >= 16.0:
                reasons.append(
                    f"the data contain long existing runs (mean run length {features.mean_run_length:.1f})"
                )
            elif top_spec.adaptive and features.is_sorted_ascending:
                reasons.append("the input is already sorted (linear adaptive best case)")
            if top_spec.range_limited and features.key_range is not None:
                reasons.append(f"the integer key range is compact (k={features.key_range:,})")
            if cons.require_stable and top_spec.stable:
                reasons.append("stability is required and preserved")
            if cons.memory_preference == MEMORY_LOW and top_spec.in_place:
                reasons.append("low auxiliary memory is preferred and it sorts in-place")
            if top.relative_time is not None and (top.relative_time - 1.0) <= tolerance:
                reasons.append("its performance is within the best performance band")
        else:
            if top_spec.requires_sorted_input:
                if top.variant == VARIANT_WITH_SORTING_COST:
                    reasons.append("sorting cost was explicitly included for unsorted input")
                else:
                    reasons.append("the input is sorted, enabling O(log n) binary search")
            else:
                reasons.append("the input requires no sorted precondition")

        reason_phrase = ", ".join(reasons) if reasons else "it achieved the lowest weighted score"
        alts = "; ".join(f"{c.algorithm_name} (score={c.score:.3f})" for c in ranking[1:4])
        excl_str = (
            "; ".join(f"{e.algorithm_name}: {e.reasons[0]}" for e in excluded)
            if excluded
            else "none"
        )
        explanation = (
            f"{top.algorithm_name} (owner: {top.owner}) recommended because {reason_phrase} "
            f"[score={top.score:.3f}, confidence={confidence}, evidence={evidence_desc}]. "
            f"Weights: time={w.time:.2f}, memory={w.memory:.2f}, risk={w.risk:.2f}, penalty={w.penalty:.2f}. "
            f"Alternatives: {alts or 'none'}. Excluded: {excl_str}."
        )
        if uncertainty_note:
            explanation = f"{explanation} {uncertainty_note}"

        checks = [
            bool(top.algorithm_name),
            bool(reason_phrase),
            "Weights:" in explanation,
            "Alternatives:" in explanation,
            (not excluded) or ("Excluded:" in explanation),
            (confidence == CONFIDENCE_HIGH) or bool(uncertainty_note),
        ]
        completeness = round(sum(1 for ok in checks if ok) / len(checks), 4)

        return RecommendationResult(
            task=task,
            recommended=top.algorithm,
            recommended_name=top.algorithm_name,
            owner=top.owner,
            confidence=confidence,
            mode=mode,
            weights=w,
            profile_vector=vec,
            zoona_rule_suggestion=zoona_suggestion,
            ranking=ranking,
            excluded=tuple(excluded),
            explanation=explanation,
            uncertainty_note=uncertainty_note,
            explanation_completeness=completeness,
        )

    def evaluate_held_out(
        self,
        *,
        task: str,
        calibration_datasets: Sequence[Dataset],
        held_out_datasets: Sequence[Dataset],
        constraints: Constraints | None = None,
        config: ExperimentConfig | None = None,
        tolerance: float = 0.25,
    ) -> HeldOutEvaluationSummary:
        """Section 3.6 & AT-10: Calibrate on calibration profiles, evaluate on held-out profiles."""
        cons = constraints or Constraints()
        cfg = config or ExperimentConfig(warmup_runs=1, repetitions=3, measure_operations=False)
        engine = BenchmarkEngine(self.registry)

        calibration_result = engine.run_experiment(
            task=task,
            datasets=calibration_datasets,
            config=cfg,
            constraints=cons,
        )
        held_out_result = engine.run_experiment(
            task=task,
            datasets=held_out_datasets,
            config=cfg,
            constraints=cons,
        )

        # Group held-out ground truth medians by dataset_id
        truth_by_ds: dict[str, list[AggregateRecord]] = {}
        for agg in held_out_result.aggregates:
            if agg.status == RUN_OK and agg.median_time_ns is not None:
                truth_by_ds.setdefault(agg.dataset_id, []).append(agg)

        rows: list[dict[str, Any]] = []
        top1_hits = 0
        tol_hits = 0
        violations = 0
        regrets: list[float] = []
        completeness_scores: list[float] = []

        for ds in held_out_datasets:
            # Recommend strictly using calibration evidence (held-out measurements withheld!)
            rec = self.recommend(
                task=task,
                features=ds.features,
                constraints=cons,
                evidence=(calibration_result,),
                dataset_id=None,
                tolerance=tolerance,
            )
            completeness_scores.append(rec.explanation_completeness)

            # Check eligible ground-truth algorithms on held-out dataset
            eligible_truth = []
            for agg in truth_by_ds.get(ds.dataset_id, []):
                spec = self.registry.get(agg.algorithm)
                if spec.evaluated_separately:
                    continue
                elig = check_eligibility(spec, ds.features, cons, enforce_preferences=True)
                if elig.eligible and elig.variant == agg.variant:
                    eligible_truth.append(agg)

            # Verify no constraint violation
            violated = False
            if rec.recommended is not None:
                chosen_spec = self.registry.get(rec.recommended)
                elig = check_eligibility(chosen_spec, ds.features, cons, enforce_preferences=True)
                if not elig.eligible or chosen_spec.evaluated_separately:
                    violated = True
                    violations += 1

            fastest_algo = None
            fastest_ns = None
            rec_ns = None
            regret = 0.0
            is_top1 = False
            within_tol = False

            if eligible_truth:
                fastest = min(eligible_truth, key=lambda a: a.median_time_ns or float("inf"))
                fastest_algo = fastest.algorithm
                fastest_ns = fastest.median_time_ns
                rec_match = next(
                    (a for a in eligible_truth if a.algorithm == rec.recommended), None
                )
                if rec_match is not None and fastest_ns and fastest_ns > 0:
                    rec_ns = rec_match.median_time_ns
                    assert rec_ns is not None
                    regret = max(0.0, (rec_ns - fastest_ns) / fastest_ns)
                    is_top1 = rec.recommended == fastest_algo
                    within_tol = regret <= tolerance
                    if is_top1:
                        top1_hits += 1
                    if within_tol:
                        tol_hits += 1
                    regrets.append(regret)

            rows.append(
                {
                    "dataset_id": ds.dataset_id,
                    "label": ds.label,
                    "recommended": rec.recommended,
                    "fastest_eligible": fastest_algo,
                    "recommended_time_ns": rec_ns,
                    "fastest_time_ns": fastest_ns,
                    "regret": round(regret, 4),
                    "top1_hit": is_top1,
                    "within_tolerance": within_tol,
                    "constraint_violation": violated,
                    "confidence": rec.confidence,
                    "explanation_completeness": rec.explanation_completeness,
                    "explanation": rec.explanation,
                }
            )

        total = len(held_out_datasets)
        return HeldOutEvaluationSummary(
            total_profiles=total,
            top1_hits=top1_hits,
            within_tolerance_hits=tol_hits,
            constraint_violations=violations,
            top1_hit_rate=round(top1_hits / total, 4) if total else 0.0,
            within_tolerance_rate=round(tol_hits / total, 4) if total else 0.0,
            mean_regret=round(sum(regrets) / len(regrets), 4) if regrets else 0.0,
            mean_explanation_completeness=(
                round(sum(completeness_scores) / len(completeness_scores), 4)
                if completeness_scores
                else 0.0
            ),
            tolerance=tolerance,
            rows=rows,
        )
