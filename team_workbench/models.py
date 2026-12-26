from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Callable

TASK_SORTING = "sorting"
TASK_SEARCHING = "searching"
TASKS = (TASK_SORTING, TASK_SEARCHING)

FAMILY_SEARCH = "search"
FAMILY_COMPARISON = "comparison"
FAMILY_NON_COMPARISON = "non_comparison"
FAMILY_HYBRID = "hybrid"

KEY_DOMAIN_COMPARABLE = "comparable"
KEY_DOMAIN_INTEGER = "integer"

MEMORY_BALANCED = "balanced"
MEMORY_LOW = "low"
MEMORY_PREFERENCES = (MEMORY_BALANCED, MEMORY_LOW)

RUN_OK = "ok"
RUN_INELIGIBLE = "ineligible"
RUN_SKIPPED = "skipped"
RUN_FAILED_VERIFICATION = "failed_verification"
RUN_TIMEOUT = "timeout"
RUN_ERROR = "error"

STATUS_COMPLETE = "complete"
STATUS_INCOMPLETE = "incomplete"

VARIANT_STANDARD = "standard"
VARIANT_WITH_SORTING_COST = "with_sorting_cost"


@dataclass(frozen=True)
class AlgorithmSpec:
    """Table 3.1 algorithm metadata & callable wired to its owner's team class."""

    key: str
    name: str
    owner: str
    owner_class: str
    task: str
    family: str
    callable_fn: Callable[..., Any]
    best_time: str
    average_time: str
    worst_time: str
    auxiliary_space: str
    stable: bool | None
    in_place: bool
    requires_sorted_input: bool
    key_condition: str
    key_domain: str = KEY_DOMAIN_COMPARABLE
    range_limited: bool = False
    adaptive: bool = False
    scalable: bool = True
    evaluated_separately: bool = False
    movement_definition: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "name": self.name,
            "owner": self.owner,
            "owner_class": self.owner_class,
            "task": self.task,
            "family": self.family,
            "best_time": self.best_time,
            "average_time": self.average_time,
            "worst_time": self.worst_time,
            "auxiliary_space": self.auxiliary_space,
            "stable": self.stable,
            "in_place": self.in_place,
            "requires_sorted_input": self.requires_sorted_input,
            "key_condition": self.key_condition,
            "key_domain": self.key_domain,
            "range_limited": self.range_limited,
            "adaptive": self.adaptive,
            "scalable": self.scalable,
            "evaluated_separately": self.evaluated_separately,
            "movement_definition": self.movement_definition,
        }


@dataclass(frozen=True)
class DataFeatures:
    """Observed dataset features profiled in Section 3.4 & 3.6."""

    size: int
    data_type: str
    is_all_int: bool
    is_sorted_ascending: bool
    is_sorted_descending: bool
    sortedness_ratio: float
    run_count: int
    mean_run_length: float
    duplicate_ratio: float
    min_value: Any
    max_value: Any
    key_range: int | None

    @property
    def range_to_size_ratio(self) -> float | None:
        if self.key_range is None or self.size <= 0:
            return None
        return self.key_range / self.size

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["range_to_size_ratio"] = self.range_to_size_ratio
        return data


@dataclass(frozen=True)
class DatasetProfile:
    """Section 3.4 versioned dataset record with generator, seed, params, features, and hash."""

    profile_version: str
    dataset_id: str
    label: str
    generator_name: str
    seed: int | None
    size: int
    distribution_params: dict[str, Any]
    observed_features: DataFeatures
    content_hash: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "profile_version": self.profile_version,
            "dataset_id": self.dataset_id,
            "label": self.label,
            "generator_name": self.generator_name,
            "seed": self.seed,
            "size": self.size,
            "distribution_params": dict(self.distribution_params),
            "observed_features": self.observed_features.as_dict(),
            "content_hash": self.content_hash,
        }


@dataclass(frozen=True)
class Dataset:
    profile: DatasetProfile
    values: tuple[Any, ...]

    @property
    def dataset_id(self) -> str:
        return self.profile.dataset_id

    @property
    def label(self) -> str:
        return self.profile.label

    @property
    def size(self) -> int:
        return self.profile.size

    @property
    def features(self) -> DataFeatures:
        return self.profile.observed_features

    def fresh_copy(self) -> list[Any]:
        """Return a fresh mutable copy before each run (Section 3.4)."""
        return list(self.values)


@dataclass(frozen=True)
class SearchTarget:
    mode: str
    value: Any
    expected_present: bool
    expected_first_index: int


@dataclass(frozen=True)
class Constraints:
    """Hard constraints & user preferences for Section 3.5 & 3.6."""

    require_stable: bool = False
    memory_preference: str = MEMORY_BALANCED
    mutation_permitted: bool = True
    include_sorting_cost: bool = False
    max_key_range: int = 100_000

    def __post_init__(self) -> None:
        if self.memory_preference not in MEMORY_PREFERENCES:
            raise ValueError(f"memory_preference must be one of {MEMORY_PREFERENCES}.")
        if self.max_key_range < 1:
            raise ValueError("max_key_range must be at least 1.")

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EligibilityResult:
    eligible: bool
    variant: str = VARIANT_STANDARD
    reasons: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "eligible": self.eligible,
            "variant": self.variant,
            "reasons": list(self.reasons),
            "notes": list(self.notes),
        }


@dataclass(frozen=True)
class OperationCounts:
    comparisons: int | None
    data_movements: int | None
    movement_definition: str
    extra: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RawRun:
    """Single measured repetition row (warm-up excluded — AT-07, Section 3.9)."""

    experiment_id: str
    dataset_id: str
    dataset_label: str
    generator_name: str
    size: int
    seed: int | None
    task: str
    target_mode: str
    algorithm: str
    algorithm_name: str
    owner: str
    variant: str
    repetition: int
    order_position: int
    status: str
    verified: bool
    elapsed_ns: int | None
    peak_memory_bytes: int | None
    comparisons: int | None
    data_movements: int | None
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AggregateRecord:
    """Section 3.9 aggregate table row with median, Q1, Q3, IQR, valid runs, and failures."""

    experiment_id: str
    dataset_id: str
    dataset_label: str
    generator_name: str
    size: int
    task: str
    target_mode: str
    algorithm: str
    algorithm_name: str
    owner: str
    variant: str
    status: str
    valid_runs: int
    failed_runs: int
    median_time_ns: float | None
    q1_time_ns: float | None
    q3_time_ns: float | None
    iqr_time_ns: float | None
    median_memory_bytes: float | None
    q1_memory_bytes: float | None
    q3_memory_bytes: float | None
    iqr_memory_bytes: float | None
    median_comparisons: float | None
    comparisons_per_element: float | None
    median_data_movements: float | None
    movement_definition: str
    reason: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class StabilityCheckResult:
    algorithm: str
    declared_stable: bool | None
    empirically_stable: bool | None
    checked: bool
    note: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ExperimentConfig:
    warmup_runs: int = 1
    repetitions: int = 10
    order_seed: int = 573
    disable_gc_during_timing: bool = True
    non_scalable_size_limit: int = 10_000
    run_timeout_seconds: float | None = 5.0
    measure_memory: bool = True
    measure_operations: bool = True
    check_stability: bool = True

    def __post_init__(self) -> None:
        if self.warmup_runs < 0:
            raise ValueError("warmup_runs must be non-negative.")
        if self.repetitions < 1:
            raise ValueError("repetitions must be at least 1.")
        if self.non_scalable_size_limit < 1:
            raise ValueError("non_scalable_size_limit must be at least 1.")
        if self.run_timeout_seconds is not None and self.run_timeout_seconds <= 0:
            raise ValueError("run_timeout_seconds must be positive when set.")

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ExperimentResult:
    experiment_id: str
    task: str
    status: str
    status_detail: str
    started_at: str
    finished_at: str
    environment: dict[str, Any]
    config: ExperimentConfig
    constraints: Constraints
    datasets: list[DatasetProfile]
    raw_runs: list[RawRun]
    aggregates: list[AggregateRecord]
    defects: list[dict[str, Any]]
    stability_checks: dict[str, StabilityCheckResult]
    planned_runs: int
    completed_runs: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "experiment_id": self.experiment_id,
            "task": self.task,
            "status": self.status,
            "status_detail": self.status_detail,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "environment": self.environment,
            "config": self.config.as_dict(),
            "constraints": self.constraints.as_dict(),
            "datasets": [d.as_dict() for d in self.datasets],
            "raw_runs": [r.as_dict() for r in self.raw_runs],
            "aggregates": [a.as_dict() for a in self.aggregates],
            "defects": list(self.defects),
            "stability_checks": {k: v.as_dict() for k, v in self.stability_checks.items()},
            "planned_runs": self.planned_runs,
            "completed_runs": self.completed_runs,
        }
