from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import time
from typing import Any, Generic, TypeVar

from algorithm_workbench.algorithms.models import AlgorithmMetadata, OperationMetrics, RunResult
from algorithm_workbench.algorithms.sorting.introsort import introsort
from algorithm_workbench.algorithms.sorting.timsort import timsort

T = TypeVar("T")

PYTHON_REFERENCE_METADATA = AlgorithmMetadata(
    name="Python Reference Sort (CPython Timsort/Powersort)",
    category="reference_sorting",
    best_time="O(n)",
    average_time="O(n log n)",
    worst_time="O(n log n)",
    auxiliary_space="O(n)",
    stable=True,
    in_place=False,
    requires_sorted_input=False,
    notes="Python's built-in sorted() instrumented with a comparison-counting wrapper.",
)


class _TrackedElement:
    __slots__ = ("value", "metrics")

    def __init__(self, value: Any, metrics: OperationMetrics) -> None:
        self.value = value
        self.metrics = metrics

    def __lt__(self, other: _TrackedElement) -> bool:
        self.metrics.comparisons += 1
        return bool(self.value < other.value)

    def __le__(self, other: _TrackedElement) -> bool:
        self.metrics.comparisons += 1
        return bool(self.value <= other.value)

    def __gt__(self, other: _TrackedElement) -> bool:
        self.metrics.comparisons += 1
        return bool(self.value > other.value)

    def __ge__(self, other: _TrackedElement) -> bool:
        self.metrics.comparisons += 1
        return bool(self.value >= other.value)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _TrackedElement):
            return NotImplemented
        self.metrics.comparisons += 1
        return bool(self.value == other.value)


@dataclass(frozen=True, slots=True)
class ReferenceComparisonReport(Generic[T]):
    input_size: int
    introsort_matches_reference: bool
    timsort_matches_reference: bool
    timsort_preserves_reference_stability: bool
    introsort_result: RunResult[list[T]]
    timsort_result: RunResult[list[T]]
    reference_result: RunResult[list[T]]


def python_reference_sort(data: Sequence[T]) -> RunResult[list[T]]:
    if isinstance(data, (str, bytes, bytearray)) or not isinstance(data, Sequence):
        raise TypeError("Input data must be a sequence of comparable elements (not str or bytes).")

    metrics = OperationMetrics()
    wrapped = [_TrackedElement(item, metrics) for item in data]

    start_time = time.perf_counter()
    sorted_wrapped = sorted(wrapped)
    elapsed = time.perf_counter() - start_time

    output: list[T] = [item.value for item in sorted_wrapped]
    return RunResult(
        output=output,
        metrics=metrics,
        elapsed_seconds=elapsed,
        metadata={
            "name": PYTHON_REFERENCE_METADATA.name,
            "category": PYTHON_REFERENCE_METADATA.category,
            "best_time": PYTHON_REFERENCE_METADATA.best_time,
            "average_time": PYTHON_REFERENCE_METADATA.average_time,
            "worst_time": PYTHON_REFERENCE_METADATA.worst_time,
            "auxiliary_space": PYTHON_REFERENCE_METADATA.auxiliary_space,
            "stable": PYTHON_REFERENCE_METADATA.stable,
            "in_place": PYTHON_REFERENCE_METADATA.in_place,
        },
    )


@dataclass(frozen=True, slots=True)
class _KeyOnlyItem:
    key: Any
    original_index: int

    def __lt__(self, other: _KeyOnlyItem) -> bool:
        return bool(self.key < other.key)

    def __le__(self, other: _KeyOnlyItem) -> bool:
        return bool(self.key <= other.key)

    def __gt__(self, other: _KeyOnlyItem) -> bool:
        return bool(self.key > other.key)

    def __ge__(self, other: _KeyOnlyItem) -> bool:
        return bool(self.key >= other.key)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _KeyOnlyItem):
            return NotImplemented
        return bool(self.key == other.key)


def compare_with_python_reference(data: Sequence[T]) -> ReferenceComparisonReport[T]:
    introsort_res = introsort(data)
    timsort_res = timsort(data)
    reference_res = python_reference_sort(data)

    tagged = [_KeyOnlyItem(key=val, original_index=idx) for idx, val in enumerate(data)]
    timsort_tagged = timsort(tagged).output
    reference_tagged = sorted(tagged)

    stability_matches = [
        (item.key, item.original_index) for item in timsort_tagged
    ] == [
        (item.key, item.original_index) for item in reference_tagged
    ]

    return ReferenceComparisonReport(
        input_size=len(data),
        introsort_matches_reference=(introsort_res.output == reference_res.output),
        timsort_matches_reference=(timsort_res.output == reference_res.output),
        timsort_preserves_reference_stability=stability_matches,
        introsort_result=introsort_res,
        timsort_result=timsort_res,
        reference_result=reference_res,
    )
