"""Shared data models used by algorithms and the benchmarking layer."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar


T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class AlgorithmMetadata:
    """Descriptive and theoretical properties of an algorithm."""

    name: str
    category: str
    best_time: str
    average_time: str
    worst_time: str
    auxiliary_space: str
    stable: bool | None = None
    in_place: bool | None = None
    requires_sorted_input: bool = False
    notes: str = ""


@dataclass(slots=True)
class OperationMetrics:
    """Operation counts collected during one algorithm execution."""

    comparisons: int = 0
    swaps: int = 0
    writes: int = 0
    recursive_calls: int = 0
    extra: dict[str, int | float | str] = field(default_factory=dict)


@dataclass(slots=True)
class RunResult(Generic[T]):
    """Standard result returned to the benchmarking and GUI layers."""

    output: T
    metrics: OperationMetrics
    elapsed_seconds: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
