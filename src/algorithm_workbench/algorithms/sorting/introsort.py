from __future__ import annotations

from collections.abc import Sequence
import time
from typing import Any, Generic, TypeVar

from algorithm_workbench.algorithms.models import AlgorithmMetadata, OperationMetrics, RunResult

T = TypeVar("T")

DEFAULT_THRESHOLD = 16

INTROSORT_METADATA = AlgorithmMetadata(
    name="IntroSort",
    category="hybrid_sorting",
    best_time="O(n log n)",
    average_time="O(n log n)",
    worst_time="O(n log n)",
    auxiliary_space="O(log n)",
    stable=False,
    in_place=True,
    requires_sorted_input=False,
    notes="Hybrid sorting combining QuickSort, HeapSort, and Insertion Sort.",
)


def compute_max_depth(n: int) -> int:
    if n <= 1:
        return 0
    return 2 * (n.bit_length() - 1)


def _select_median_of_three(
    arr: list[Any],
    low: int,
    mid: int,
    high_inclusive: int,
    metrics: OperationMetrics,
) -> tuple[Any, int]:
    a, b, c = arr[low], arr[mid], arr[high_inclusive]

    metrics.comparisons += 1
    if a < b:
        metrics.comparisons += 1
        if b < c:
            return b, mid
        metrics.comparisons += 1
        if a < c:
            return c, high_inclusive
        return a, low
    else:
        metrics.comparisons += 1
        if a < c:
            return a, low
        metrics.comparisons += 1
        if b < c:
            return c, high_inclusive
        return b, mid


def _partition_pivot(
    arr: list[Any],
    low: int,
    high: int,
    metrics: OperationMetrics,
) -> int:
    mid = low + (high - low - 1) // 2
    pivot, _ = _select_median_of_three(arr, low, mid, high - 1, metrics)

    i = low
    j = high - 1
    while True:
        while i <= j:
            metrics.comparisons += 1
            if arr[i] < pivot:
                i += 1
            else:
                break

        while i <= j:
            metrics.comparisons += 1
            if arr[j] >= pivot:
                j -= 1
            else:
                break

        if i < j:
            arr[i], arr[j] = arr[j], arr[i]
            metrics.swaps += 1
            metrics.writes += 2
            i += 1
            j -= 1
        else:
            break

    if i == low:
        pivot_pos = low
        for k in range(low, high):
            metrics.comparisons += 1
            if arr[k] == pivot:
                pivot_pos = k
                break
        if pivot_pos != low:
            arr[low], arr[pivot_pos] = arr[pivot_pos], arr[low]
            metrics.swaps += 1
            metrics.writes += 2
        return low + 1

    return i


def _sift_down(
    arr: list[Any],
    base: int,
    root: int,
    heap_size: int,
    metrics: OperationMetrics,
) -> None:
    while True:
        left_child = 2 * root + 1
        if left_child >= heap_size:
            break

        largest = root
        metrics.comparisons += 1
        if arr[base + left_child] > arr[base + largest]:
            largest = left_child

        right_child = left_child + 1
        if right_child < heap_size:
            metrics.comparisons += 1
            if arr[base + right_child] > arr[base + largest]:
                largest = right_child

        if largest == root:
            break

        arr[base + root], arr[base + largest] = arr[base + largest], arr[base + root]
        metrics.swaps += 1
        metrics.writes += 2
        root = largest


def _heapsort_slice(
    arr: list[Any],
    low: int,
    high: int,
    metrics: OperationMetrics,
) -> None:
    size = high - low
    if size <= 1:
        return

    for start in range((size // 2) - 1, -1, -1):
        _sift_down(arr, low, start, size, metrics)

    for end in range(size - 1, 0, -1):
        arr[low], arr[low + end] = arr[low + end], arr[low]
        metrics.swaps += 1
        metrics.writes += 2
        _sift_down(arr, low, 0, end, metrics)


def _insertion_sort_range(
    arr: list[Any],
    low: int,
    high: int,
    metrics: OperationMetrics,
) -> None:
    for i in range(low + 1, high):
        key = arr[i]
        j = i - 1
        shifted = False
        while j >= low:
            metrics.comparisons += 1
            if arr[j] > key:
                arr[j + 1] = arr[j]
                metrics.writes += 1
                metrics.swaps += 1
                shifted = True
                j -= 1
            else:
                break
        if shifted:
            arr[j + 1] = key
            metrics.writes += 1


def _introsort_aux(
    arr: list[Any],
    low: int,
    high: int,
    depth_remaining: int,
    threshold: int,
    metrics: OperationMetrics,
) -> None:
    size = high - low
    if size <= threshold:
        return

    if depth_remaining == 0:
        metrics.extra["heapsort_fallbacks"] = int(metrics.extra["heapsort_fallbacks"]) + 1
        _heapsort_slice(arr, low, high, metrics)
        return

    metrics.extra["quicksort_partitions"] = int(metrics.extra["quicksort_partitions"]) + 1
    cut = _partition_pivot(arr, low, high, metrics)

    metrics.recursive_calls += 2
    _introsort_aux(arr, low, cut, depth_remaining - 1, threshold, metrics)
    _introsort_aux(arr, cut, high, depth_remaining - 1, threshold, metrics)


def introsort(
    data: Sequence[T],
    *,
    threshold: int = DEFAULT_THRESHOLD,
    max_depth: int | None = None,
    in_place: bool = False,
) -> RunResult[list[T]]:
    if isinstance(data, (str, bytes, bytearray)) or not isinstance(data, Sequence):
        raise TypeError("Input data must be a sequence of comparable elements (not str or bytes).")
    if threshold < 1:
        raise ValueError("threshold must be at least 1.")
    if max_depth is not None and max_depth < 0:
        raise ValueError("max_depth must be non-negative when specified.")

    arr: list[T] = data if (in_place and isinstance(data, list)) else list(data)
    n = len(arr)
    depth_limit = compute_max_depth(n) if max_depth is None else max_depth

    metrics = OperationMetrics(
        extra={
            "quicksort_partitions": 0,
            "heapsort_fallbacks": 0,
            "insertion_sort_passes": 0,
            "max_depth_limit": depth_limit,
            "threshold": threshold,
        }
    )

    start_time = time.perf_counter()

    if n > 1:
        _introsort_aux(arr, 0, n, depth_limit, threshold, metrics)
        metrics.extra["insertion_sort_passes"] = 1
        _insertion_sort_range(arr, 0, n, metrics)

    elapsed = time.perf_counter() - start_time

    return RunResult(
        output=arr,
        metrics=metrics,
        elapsed_seconds=elapsed,
        metadata={
            "name": INTROSORT_METADATA.name,
            "category": INTROSORT_METADATA.category,
            "best_time": INTROSORT_METADATA.best_time,
            "average_time": INTROSORT_METADATA.average_time,
            "worst_time": INTROSORT_METADATA.worst_time,
            "auxiliary_space": INTROSORT_METADATA.auxiliary_space,
            "stable": INTROSORT_METADATA.stable,
            "in_place": INTROSORT_METADATA.in_place,
            "threshold": threshold,
            "max_depth_limit": depth_limit,
        },
    )


class IntroSort(Generic[T]):
    metadata: AlgorithmMetadata = INTROSORT_METADATA

    def __init__(
        self,
        *,
        threshold: int = DEFAULT_THRESHOLD,
        max_depth: int | None = None,
    ) -> None:
        if threshold < 1:
            raise ValueError("threshold must be at least 1.")
        if max_depth is not None and max_depth < 0:
            raise ValueError("max_depth must be non-negative when specified.")
        self.threshold = threshold
        self.max_depth = max_depth

    def sort(self, data: Sequence[T], *, in_place: bool = False) -> RunResult[list[T]]:
        return introsort(
            data,
            threshold=self.threshold,
            max_depth=self.max_depth,
            in_place=in_place,
        )

    def __call__(self, data: Sequence[T], *, in_place: bool = False) -> RunResult[list[T]]:
        return self.sort(data, in_place=in_place)
