"""IntroSort (Introspective Sort) implementation with operation instrumentation.

References:
    - Musser, D. R. (1997). "Introspective Sorting and Selection Algorithms."
      Software: Practice and Experience, 27(8), 983-993.
    - Lammich, P. (2020). "Efficient Verified Implementation of Introsort and Pdqsort."
      IJCAR 2020, Lecture Notes in Artificial Intelligence, vol. 12167, pp. 307-323.
      https://doi.org/10.1007/978-3-030-51054-1_18
    - Akobre, S., Wiredu, J. K., Aabaah, I., & Wumpini, U. A. (2025).
      "A Unified Framework for Theoretical and Experimental Evaluation of Classical
      and Modern Sorting Algorithms in Real-Time Systems." Journal of Information
      Systems and Informatics, 7(4), 3143-3185.
      https://doi.org/10.63158/journalisi.v7i4.1287
"""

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
    notes=(
        "Unstable, in-place hybrid sorting algorithm combining QuickSort "
        "(median-of-three pivot), HeapSort fallback when recursion depth reaches "
        "2 * floor(log2(n)), and a final Insertion Sort pass for small subarrays."
    ),
)


def compute_max_depth(n: int) -> int:
    """Compute the standard IntroSort recursion depth limit 2 * floor(log2(n))."""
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
    """Return the median value and index among (low, mid, high_inclusive)."""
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
    """Partition slice arr[low:high] around the median-of-three pivot.

    Elements strictly less than the pivot are placed in arr[low:cut], and
    elements greater than or equal to the pivot are placed in arr[cut:high].
    If all elements in the slice are >= pivot (so cut == low), the minimum
    (pivot) is placed at arr[low] and cut = low + 1 is returned to guarantee
    partition progress.
    """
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
        # Every element in arr[low:high] is >= pivot (e.g., all duplicates or
        # pivot is the minimum). Move an occurrence of pivot to arr[low] and
        # advance cut by 1 so the recursion strictly shrinks the slice.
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
    """Restore max-heap property within slice starting at `base`."""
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
    """Sort slice arr[low:high] in-place using max-heap HeapSort."""
    size = high - low
    if size <= 1:
        return

    # Phase 1: Build max-heap in-place
    for start in range((size // 2) - 1, -1, -1):
        _sift_down(arr, low, start, size, metrics)

    # Phase 2: Repeatedly extract maximum element to the end of the slice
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
    """Sort arr[low:high] in-place using Insertion Sort (FINAL_INSORT)."""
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
    """Recursive IntroSort helper (INTROSORT_AUX)."""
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
    """Sort a sequence in ascending order using IntroSort and return metrics.

    Args:
        data: Input sequence of mutually comparable elements (not str or bytes).
        threshold: Subarray size cutoff at or below which QuickSort stops and
            defers to the final Insertion Sort pass (default: 16).
        max_depth: Optional override for maximum QuickSort recursion depth.
            Defaults to ``2 * floor(log2(n))``.
        in_place: If True and ``data`` is a ``list``, sort ``data`` directly
            in-place; otherwise sort a shallow list copy.

    Returns:
        RunResult containing the sorted list, OperationMetrics, elapsed time,
        and algorithm metadata.

    Raises:
        TypeError: If ``data`` is not a sequence, is a ``str``/``bytes``, or
            contains elements that cannot be compared.
        ValueError: If ``threshold < 1`` or ``max_depth < 0``.
    """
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
    """Object-oriented interface for IntroSort compatible with the workbench."""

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
        """Execute IntroSort on ``data`` and return a ``RunResult``."""
        return introsort(
            data,
            threshold=self.threshold,
            max_depth=self.max_depth,
            in_place=in_place,
        )

    def __call__(self, data: Sequence[T], *, in_place: bool = False) -> RunResult[list[T]]:
        """Allow calling the instance directly like a function."""
        return self.sort(data, in_place=in_place)
