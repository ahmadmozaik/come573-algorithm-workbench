from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import time
from typing import Any, Generic, TypeVar

from algorithm_workbench.algorithms.models import AlgorithmMetadata, OperationMetrics, RunResult

T = TypeVar("T")

DEFAULT_MIN_MERGE = 32
DEFAULT_MIN_GALLOP = 7

TIMSORT_METADATA = AlgorithmMetadata(
    name="TimSort",
    category="hybrid_sorting",
    best_time="O(n)",
    average_time="O(n log n)",
    worst_time="O(n log n)",
    auxiliary_space="O(n)",
    stable=True,
    in_place=False,
    requires_sorted_input=False,
    notes="Adaptive, stable hybrid sorting combining Merge Sort, Insertion Sort, and Galloping Mode.",
)


@dataclass(slots=True)
class _Run:
    start: int
    length: int


def compute_min_run(n: int, min_merge: int = DEFAULT_MIN_MERGE) -> int:
    if n < 0:
        raise ValueError("n must be non-negative.")
    if min_merge < 1:
        raise ValueError("min_merge must be at least 1.")
    r = 0
    while n >= min_merge:
        r |= n & 1
        n >>= 1
    return n + r


def _reverse_slice(
    arr: list[Any],
    low: int,
    high: int,
    metrics: OperationMetrics,
) -> None:
    i = low
    j = high - 1
    while i < j:
        arr[i], arr[j] = arr[j], arr[i]
        metrics.swaps += 1
        metrics.writes += 2
        i += 1
        j -= 1


def _count_run_and_make_ascending(
    arr: list[Any],
    low: int,
    high: int,
    metrics: OperationMetrics,
) -> int:
    run_hi = low + 1
    if run_hi == high:
        return 1

    metrics.comparisons += 1
    if arr[run_hi] < arr[low]:
        run_hi += 1
        while run_hi < high:
            metrics.comparisons += 1
            if arr[run_hi] < arr[run_hi - 1]:
                run_hi += 1
            else:
                break
        _reverse_slice(arr, low, run_hi, metrics)
        metrics.extra["reversed_runs"] = int(metrics.extra["reversed_runs"]) + 1
    else:
        run_hi += 1
        while run_hi < high:
            metrics.comparisons += 1
            if not (arr[run_hi] < arr[run_hi - 1]):
                run_hi += 1
            else:
                break

    return run_hi - low


def _insertion_sort_extend(
    arr: list[Any],
    low: int,
    high: int,
    start: int,
    metrics: OperationMetrics,
) -> None:
    if start <= low:
        start = low + 1

    for i in range(start, high):
        pivot = arr[i]
        j = i - 1
        shifted = False
        while j >= low:
            metrics.comparisons += 1
            if arr[j] > pivot:
                arr[j + 1] = arr[j]
                metrics.writes += 1
                metrics.swaps += 1
                shifted = True
                j -= 1
            else:
                break
        if shifted:
            arr[j + 1] = pivot
            metrics.writes += 1


def _gallop_right(
    key: Any,
    seq: list[Any],
    base: int,
    length: int,
    metrics: OperationMetrics,
) -> int:
    if length <= 0:
        return 0

    metrics.comparisons += 1
    if key < seq[base]:
        return 0

    last_ofs = 0
    ofs = 1
    while ofs < length:
        metrics.comparisons += 1
        if key < seq[base + ofs]:
            break
        last_ofs = ofs
        ofs = (ofs << 1) + 1
        if ofs <= 0:
            ofs = length
    if ofs > length:
        ofs = length

    left = last_ofs + 1
    right = ofs
    while left < right:
        mid = left + ((right - left) >> 1)
        metrics.comparisons += 1
        if key < seq[base + mid]:
            right = mid
        else:
            left = mid + 1
    return right


def _gallop_left(
    key: Any,
    seq: list[Any],
    base: int,
    length: int,
    metrics: OperationMetrics,
) -> int:
    if length <= 0:
        return 0

    metrics.comparisons += 1
    if not (seq[base] < key):
        return 0

    last_ofs = 0
    ofs = 1
    while ofs < length:
        metrics.comparisons += 1
        if not (seq[base + ofs] < key):
            break
        last_ofs = ofs
        ofs = (ofs << 1) + 1
        if ofs <= 0:
            ofs = length
    if ofs > length:
        ofs = length

    left = last_ofs + 1
    right = ofs
    while left < right:
        mid = left + ((right - left) >> 1)
        metrics.comparisons += 1
        if seq[base + mid] < key:
            left = mid + 1
        else:
            right = mid
    return right


def _merge_runs(
    arr: list[Any],
    run1: _Run,
    run2: _Run,
    min_gallop: int,
    metrics: OperationMetrics,
) -> None:
    base1, len1 = run1.start, run1.length
    base2, len2 = run2.start, run2.length

    metrics.extra["merges_performed"] = int(metrics.extra["merges_performed"]) + 1

    left_buf = arr[base1 : base1 + len1]
    right_buf = arr[base2 : base2 + len2]
    aux_used = min(len1, len2)
    if aux_used > int(metrics.extra["max_aux_buffer_size"]):
        metrics.extra["max_aux_buffer_size"] = aux_used

    i = 0
    j = 0
    dest = base1
    left_wins = 0
    right_wins = 0

    while i < len1 and j < len2:
        metrics.comparisons += 1
        if right_buf[j] < left_buf[i]:
            arr[dest] = right_buf[j]
            metrics.writes += 1
            j += 1
            right_wins += 1
            left_wins = 0
        else:
            arr[dest] = left_buf[i]
            metrics.writes += 1
            i += 1
            left_wins += 1
            right_wins = 0
        dest += 1

        if (left_wins >= min_gallop or right_wins >= min_gallop) and i < len1 and j < len2:
            metrics.extra["gallop_activations"] = int(metrics.extra["gallop_activations"]) + 1

            while i < len1 and j < len2:
                if left_wins >= min_gallop:
                    count1 = _gallop_right(right_buf[j], left_buf, i, len1 - i, metrics)
                    if count1 > 0:
                        arr[dest : dest + count1] = left_buf[i : i + count1]
                        dest += count1
                        i += count1
                        metrics.writes += count1
                        metrics.extra["galloped_elements"] = (
                            int(metrics.extra["galloped_elements"]) + count1
                        )
                    if i >= len1:
                        break
                    arr[dest] = right_buf[j]
                    dest += 1
                    j += 1
                    metrics.writes += 1
                    left_wins = 0
                    right_wins = 1
                    if count1 < min_gallop:
                        break
                else:
                    count2 = _gallop_left(left_buf[i], right_buf, j, len2 - j, metrics)
                    if count2 > 0:
                        arr[dest : dest + count2] = right_buf[j : j + count2]
                        dest += count2
                        j += count2
                        metrics.writes += count2
                        metrics.extra["galloped_elements"] = (
                            int(metrics.extra["galloped_elements"]) + count2
                        )
                    if j >= len2:
                        break
                    arr[dest] = left_buf[i]
                    dest += 1
                    i += 1
                    metrics.writes += 1
                    right_wins = 0
                    left_wins = 1
                    if count2 < min_gallop:
                        break

    if i < len1:
        remaining = len1 - i
        arr[dest : dest + remaining] = left_buf[i:len1]
        metrics.writes += remaining
    elif j < len2:
        remaining = len2 - j
        arr[dest : dest + remaining] = right_buf[j:len2]
        metrics.writes += remaining


def _merge_at(
    arr: list[Any],
    stack: list[_Run],
    idx: int,
    min_gallop: int,
    metrics: OperationMetrics,
) -> None:
    run1 = stack[idx]
    run2 = stack[idx + 1]
    _merge_runs(arr, run1, run2, min_gallop, metrics)
    stack[idx] = _Run(start=run1.start, length=run1.length + run2.length)
    del stack[idx + 1]


def _merge_collapse(
    arr: list[Any],
    stack: list[_Run],
    min_gallop: int,
    metrics: OperationMetrics,
) -> None:
    while len(stack) > 1:
        n = len(stack) - 2
        if (
            n > 0 and stack[n - 1].length <= stack[n].length + stack[n + 1].length
        ) or (
            n > 1 and stack[n - 2].length <= stack[n - 1].length + stack[n].length
        ):
            if stack[n - 1].length < stack[n + 1].length:
                n -= 1
            _merge_at(arr, stack, n, min_gallop, metrics)
        elif stack[n].length <= stack[n + 1].length:
            _merge_at(arr, stack, n, min_gallop, metrics)
        else:
            break


def _merge_force_collapse(
    arr: list[Any],
    stack: list[_Run],
    min_gallop: int,
    metrics: OperationMetrics,
) -> None:
    while len(stack) > 1:
        n = len(stack) - 2
        if n > 0 and stack[n - 1].length < stack[n + 1].length:
            n -= 1
        _merge_at(arr, stack, n, min_gallop, metrics)


def timsort(
    data: Sequence[T],
    *,
    min_run: int | None = None,
    min_gallop: int = DEFAULT_MIN_GALLOP,
    in_place: bool = False,
) -> RunResult[list[T]]:
    if isinstance(data, (str, bytes, bytearray)) or not isinstance(data, Sequence):
        raise TypeError("Input data must be a sequence of comparable elements (not str or bytes).")
    if min_run is not None and min_run < 1:
        raise ValueError("min_run must be at least 1 when specified.")
    if min_gallop < 1:
        raise ValueError("min_gallop must be at least 1.")

    arr: list[T] = data if (in_place and isinstance(data, list)) else list(data)
    n = len(arr)
    effective_min_run = compute_min_run(n) if min_run is None else min_run

    metrics = OperationMetrics(
        extra={
            "natural_runs_detected": 0,
            "reversed_runs": 0,
            "runs_extended": 0,
            "merges_performed": 0,
            "gallop_activations": 0,
            "galloped_elements": 0,
            "max_aux_buffer_size": 0,
            "min_run": effective_min_run,
            "min_gallop": min_gallop,
        }
    )

    start_time = time.perf_counter()

    if n > 1:
        stack: list[_Run] = []
        low = 0
        remaining = n

        while remaining > 0:
            run_len = _count_run_and_make_ascending(arr, low, n, metrics)
            metrics.extra["natural_runs_detected"] = (
                int(metrics.extra["natural_runs_detected"]) + 1
            )

            force_len = min(remaining, effective_min_run)
            if run_len < force_len:
                _insertion_sort_extend(arr, low, low + force_len, low + run_len, metrics)
                metrics.extra["runs_extended"] = int(metrics.extra["runs_extended"]) + 1
                run_len = force_len

            stack.append(_Run(start=low, length=run_len))
            _merge_collapse(arr, stack, min_gallop, metrics)

            low += run_len
            remaining -= run_len

        _merge_force_collapse(arr, stack, min_gallop, metrics)

    elapsed = time.perf_counter() - start_time

    return RunResult(
        output=arr,
        metrics=metrics,
        elapsed_seconds=elapsed,
        metadata={
            "name": TIMSORT_METADATA.name,
            "category": TIMSORT_METADATA.category,
            "best_time": TIMSORT_METADATA.best_time,
            "average_time": TIMSORT_METADATA.average_time,
            "worst_time": TIMSORT_METADATA.worst_time,
            "auxiliary_space": TIMSORT_METADATA.auxiliary_space,
            "stable": TIMSORT_METADATA.stable,
            "in_place": TIMSORT_METADATA.in_place,
            "min_run": effective_min_run,
            "min_gallop": min_gallop,
        },
    )


class TimSort(Generic[T]):
    metadata: AlgorithmMetadata = TIMSORT_METADATA

    def __init__(
        self,
        *,
        min_run: int | None = None,
        min_gallop: int = DEFAULT_MIN_GALLOP,
    ) -> None:
        if min_run is not None and min_run < 1:
            raise ValueError("min_run must be at least 1 when specified.")
        if min_gallop < 1:
            raise ValueError("min_gallop must be at least 1.")
        self.min_run = min_run
        self.min_gallop = min_gallop

    def sort(self, data: Sequence[T], *, in_place: bool = False) -> RunResult[list[T]]:
        return timsort(
            data,
            min_run=self.min_run,
            min_gallop=self.min_gallop,
            in_place=in_place,
        )

    def __call__(self, data: Sequence[T], *, in_place: bool = False) -> RunResult[list[T]]:
        return self.sort(data, in_place=in_place)
