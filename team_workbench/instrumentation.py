from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

from team_workbench.models import (
    KEY_DOMAIN_INTEGER,
    TASK_SEARCHING,
    AlgorithmSpec,
    OperationCounts,
    StabilityCheckResult,
)


class _Counter:
    def __init__(self) -> None:
        self.comparisons = 0


class _TrackedValue:
    """Comparison-counting proxy passed directly into member algorithms (non-timed pass)."""

    __slots__ = ("value", "counter")

    def __init__(self, value: Any, counter: _Counter) -> None:
        self.value = value
        self.counter = counter

    def __lt__(self, other: _TrackedValue) -> bool:
        self.counter.comparisons += 1
        return bool(self.value < other.value)

    def __le__(self, other: _TrackedValue) -> bool:
        self.counter.comparisons += 1
        return bool(self.value <= other.value)

    def __gt__(self, other: _TrackedValue) -> bool:
        self.counter.comparisons += 1
        return bool(self.value > other.value)

    def __ge__(self, other: _TrackedValue) -> bool:
        self.counter.comparisons += 1
        return bool(self.value >= other.value)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _TrackedValue):
            return NotImplemented
        self.counter.comparisons += 1
        return bool(self.value == other.value)


@dataclass(frozen=True)
class _StableRecord:
    """Keyed record comparing strictly on `key` to test AT-03 stability."""

    key: int
    original_index: int

    def __lt__(self, other: _StableRecord) -> bool:
        return self.key < other.key

    def __le__(self, other: _StableRecord) -> bool:
        return self.key <= other.key

    def __gt__(self, other: _StableRecord) -> bool:
        return self.key > other.key

    def __ge__(self, other: _StableRecord) -> bool:
        return self.key >= other.key

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _StableRecord):
            return NotImplemented
        return self.key == other.key


def _count_data_movements_for_sort(algo_key: str, data: Sequence[Any]) -> tuple[int, dict[str, Any]]:
    """Measure data movements matching each team member's exact algorithm logic."""
    items = list(data)
    n = len(items)
    if n <= 1:
        return 0, {}

    if algo_key == "selection_sort":
        swaps = 0
        for i in range(n - 1):
            min_idx = i
            for j in range(i + 1, n):
                if items[j] < items[min_idx]:
                    min_idx = j
            if min_idx != i:
                items[i], items[min_idx] = items[min_idx], items[i]
                swaps += 1
        return swaps * 2, {"swaps": swaps}

    if algo_key == "bubble_sort":
        swaps = 0
        for i in range(n - 1):
            swapped = False
            for j in range(n - 1 - i):
                if items[j] > items[j + 1]:
                    items[j], items[j + 1] = items[j + 1], items[j]
                    swaps += 1
                    swapped = True
            if not swapped:
                break
        return swaps * 2, {"swaps": swaps}

    if algo_key == "insertion_sort":
        writes = 0
        shifts = 0
        for i in range(1, n):
            current = items[i]
            j = i - 1
            while j >= 0 and items[j] > current:
                items[j + 1] = items[j]
                shifts += 1
                writes += 1
                j -= 1
            items[j + 1] = current
            writes += 1
        return writes, {"shifts": shifts}

    if algo_key == "cycle_sort":
        writes = 0
        for cycle_start in range(n - 1):
            item = items[cycle_start]
            pos = cycle_start
            for i in range(cycle_start + 1, n):
                if items[i] < item:
                    pos += 1
            if pos == cycle_start:
                continue
            while pos < n and item == items[pos]:
                pos += 1
            if pos == n:
                continue
            items[pos], item = item, items[pos]
            writes += 1
            while pos != cycle_start:
                pos = cycle_start
                for i in range(cycle_start + 1, n):
                    if items[i] < item:
                        pos += 1
                while pos < n and item == items[pos]:
                    pos += 1
                if pos == n:
                    break
                items[pos], item = item, items[pos]
                writes += 1
        return writes, {"placements": writes}

    if algo_key == "merge_sort":
        buffer = items.copy()
        writes = 0

        def sort_m(lo: int, hi: int) -> None:
            nonlocal writes
            if hi - lo < 2:
                return
            mid = (lo + hi) // 2
            sort_m(lo, mid)
            sort_m(mid, hi)
            i, j = lo, mid
            for k in range(lo, hi):
                if i < mid and (j == hi or not items[j] < items[i]):
                    buffer[k] = items[i]
                    i += 1
                else:
                    buffer[k] = items[j]
                    j += 1
                writes += 1
            items[lo:hi] = buffer[lo:hi]
            writes += hi - lo

        sort_m(0, n)
        return writes, {"buffer_and_copyback_writes": writes}

    if algo_key == "three_way_merge_sort":
        buffer = items.copy()
        writes = 0

        def sort_3(lo: int, hi: int) -> None:
            nonlocal writes
            length = hi - lo
            if length < 2:
                return
            mid1 = lo + (length + 2) // 3
            mid2 = lo + (2 * length + 2) // 3
            sort_3(lo, mid1)
            sort_3(mid1, mid2)
            sort_3(mid2, hi)
            positions = [lo, mid1, mid2]
            ends = [mid1, mid2, hi]
            for k in range(lo, hi):
                chosen = -1
                for run in range(3):
                    if positions[run] < ends[run]:
                        if chosen == -1 or items[positions[run]] < items[positions[chosen]]:
                            chosen = run
                buffer[k] = items[positions[chosen]]
                positions[chosen] += 1
                writes += 1
            items[lo:hi] = buffer[lo:hi]
            writes += length

        sort_3(0, n)
        return writes, {"buffer_and_copyback_writes": writes}

    if algo_key == "heap_sort":
        swaps = 0

        def sift_down(root: int, end: int) -> None:
            nonlocal swaps
            while 2 * root + 1 < end:
                child = 2 * root + 1
                if child + 1 < end and items[child] < items[child + 1]:
                    child += 1
                if not items[root] < items[child]:
                    break
                items[root], items[child] = items[child], items[root]
                swaps += 1
                root = child

        for root in range(n // 2 - 1, -1, -1):
            sift_down(root, n)
        for end in range(n - 1, 0, -1):
            items[0], items[end] = items[end], items[0]
            swaps += 1
            sift_down(0, end)
        return swaps * 2, {"swaps": swaps}

    if algo_key == "quick_sort":
        swaps = 0
        stack = [(0, n - 1)]
        while stack:
            lo, hi = stack.pop()
            while lo < hi:
                a, b, c = items[lo], items[(lo + hi) // 2], items[hi]
                if b < a:
                    a, b = b, a
                if c < b:
                    b, c = c, b
                if b < a:
                    a, b = b, a
                pivot = b
                lt, i, gt = lo, lo, hi
                while i <= gt:
                    if items[i] < pivot:
                        items[lt], items[i] = items[i], items[lt]
                        swaps += 1
                        lt += 1
                        i += 1
                    elif pivot < items[i]:
                        items[i], items[gt] = items[gt], items[i]
                        swaps += 1
                        gt -= 1
                    else:
                        i += 1
                if lt - lo < hi - gt:
                    if gt + 1 < hi:
                        stack.append((gt + 1, hi))
                    hi = lt - 1
                else:
                    if lo < lt - 1:
                        stack.append((lo, lt - 1))
                    lo = gt + 1
        return swaps * 2, {"swaps": swaps}

    if algo_key == "counting_sort":
        # n count table increments + n output placements
        lo_v, hi_v = min(items), max(items)
        return 2 * n, {"key_range": hi_v - lo_v + 1}

    if algo_key == "radix_sort":
        neg = [-v for v in items if v < 0]
        non_neg = [v for v in items if v >= 0]
        passes = 0
        writes = 0
        for group in (neg, non_neg):
            if not group:
                continue
            largest = max(group)
            exp = 1
            if largest == 0:
                continue
            while largest // exp > 0:
                passes += 1
                writes += len(group)
                exp *= 10
        return writes + n, {"digit_passes": passes}

    if algo_key == "introsort":
        threshold = 16
        depth_limit = 2 * (n.bit_length() - 1)
        swaps = 0
        writes = 0
        fallbacks = 0

        def median_of_three(lo: int, mid: int, hi_inc: int):
            a, b, c = items[lo], items[mid], items[hi_inc]
            if a < b:
                if b < c:
                    return b
                return c if a < c else a
            if a < c:
                return a
            return c if b < c else b

        def partition(lo: int, hi: int) -> int:
            nonlocal swaps, writes
            mid = lo + (hi - lo - 1) // 2
            pivot = median_of_three(lo, mid, hi - 1)
            i, j = lo, hi - 1
            while True:
                while i <= j and items[i] < pivot:
                    i += 1
                while i <= j and not (items[j] < pivot):
                    j -= 1
                if i < j:
                    items[i], items[j] = items[j], items[i]
                    swaps += 1
                    writes += 2
                    i += 1
                    j -= 1
                else:
                    break
            if i == lo:
                pivot_pos = lo
                for k in range(lo, hi):
                    if not (items[k] < pivot) and not (pivot < items[k]):
                        pivot_pos = k
                        break
                if pivot_pos != lo:
                    items[lo], items[pivot_pos] = items[pivot_pos], items[lo]
                    swaps += 1
                    writes += 2
                return lo + 1
            return i

        def sift_down_i(base: int, root: int, heap_size: int) -> None:
            nonlocal swaps, writes
            while True:
                left = 2 * root + 1
                if left >= heap_size:
                    break
                largest = root
                if items[base + largest] < items[base + left]:
                    largest = left
                right = left + 1
                if right < heap_size and items[base + largest] < items[base + right]:
                    largest = right
                if largest == root:
                    break
                items[base + root], items[base + largest] = (
                    items[base + largest],
                    items[base + root],
                )
                swaps += 1
                writes += 2
                root = largest

        def heapsort_i(lo: int, hi: int) -> None:
            nonlocal swaps, writes
            size = hi - lo
            for start in range((size // 2) - 1, -1, -1):
                sift_down_i(lo, start, size)
            for end in range(size - 1, 0, -1):
                items[lo], items[lo + end] = items[lo + end], items[lo]
                swaps += 1
                writes += 2
                sift_down_i(lo, 0, end)

        def aux(lo: int, hi: int, rem: int) -> None:
            nonlocal fallbacks
            while hi - lo > threshold:
                if rem == 0:
                    fallbacks += 1
                    heapsort_i(lo, hi)
                    return
                rem -= 1
                cut = partition(lo, hi)
                if cut - lo < hi - cut:
                    aux(lo, cut, rem)
                    lo = cut
                else:
                    aux(cut, hi, rem)
                    hi = cut

        aux(0, n, depth_limit)
        for i in range(1, n):
            key = items[i]
            j = i - 1
            shifted = False
            while j >= 0 and key < items[j]:
                items[j + 1] = items[j]
                writes += 1
                shifted = True
                j -= 1
            if shifted:
                items[j + 1] = key
                writes += 1
        return writes, {"swaps": swaps, "heapsort_fallbacks": fallbacks}

    if algo_key == "timsort":
        r_bit = 0
        tmp_n = n
        while tmp_n >= 32:
            r_bit |= tmp_n & 1
            tmp_n >>= 1
        min_run = tmp_n + r_bit
        writes = 0
        merges = 0

        def reverse_s(lo: int, hi: int) -> None:
            nonlocal writes
            i, j = lo, hi - 1
            while i < j:
                items[i], items[j] = items[j], items[i]
                writes += 2
                i += 1
                j -= 1

        def count_run(lo: int, hi: int) -> int:
            run_hi = lo + 1
            if run_hi == hi:
                return 1
            if items[run_hi] < items[lo]:
                run_hi += 1
                while run_hi < hi and items[run_hi] < items[run_hi - 1]:
                    run_hi += 1
                reverse_s(lo, run_hi)
            else:
                run_hi += 1
                while run_hi < hi and not (items[run_hi] < items[run_hi - 1]):
                    run_hi += 1
            return run_hi - lo

        def insert_ext(lo: int, hi: int, start: int) -> None:
            nonlocal writes
            if start <= lo:
                start = lo + 1
            for i in range(start, hi):
                pivot = items[i]
                j = i - 1
                shifted = False
                while j >= lo and pivot < items[j]:
                    items[j + 1] = items[j]
                    writes += 1
                    shifted = True
                    j -= 1
                if shifted:
                    items[j + 1] = pivot
                    writes += 1

        def merge_r(b1: int, l1: int, b2: int, l2: int) -> None:
            nonlocal writes, merges
            merges += 1
            left_b = items[b1 : b1 + l1]
            right_b = items[b2 : b2 + l2]
            i = j = 0
            dest = b1
            while i < l1 and j < l2:
                if right_b[j] < left_b[i]:
                    items[dest] = right_b[j]
                    j += 1
                else:
                    items[dest] = left_b[i]
                    i += 1
                dest += 1
                writes += 1
            if i < l1:
                items[dest : dest + (l1 - i)] = left_b[i:l1]
                writes += l1 - i
            elif j < l2:
                items[dest : dest + (l2 - j)] = right_b[j:l2]
                writes += l2 - j

        stack: list[tuple[int, int]] = []

        def merge_at(idx: int) -> None:
            b1, l1 = stack[idx]
            b2, l2 = stack[idx + 1]
            merge_r(b1, l1, b2, l2)
            stack[idx] = (b1, l1 + l2)
            del stack[idx + 1]

        low = 0
        rem = n
        while rem > 0:
            rl = count_run(low, n)
            fl = min(rem, min_run)
            if rl < fl:
                insert_ext(low, low + fl, low + rl)
                rl = fl
            stack.append((low, rl))
            while len(stack) > 1:
                k = len(stack) - 2
                if (k > 0 and stack[k - 1][1] <= stack[k][1] + stack[k + 1][1]) or (
                    k > 1 and stack[k - 2][1] <= stack[k - 1][1] + stack[k][1]
                ):
                    if stack[k - 1][1] < stack[k + 1][1]:
                        k -= 1
                    merge_at(k)
                elif stack[k][1] <= stack[k + 1][1]:
                    merge_at(k)
                else:
                    break
            low += rl
            rem -= rl
        while len(stack) > 1:
            k = len(stack) - 2
            if k > 0 and stack[k - 1][1] < stack[k + 1][1]:
                k -= 1
            merge_at(k)
        return writes, {"merges": merges, "min_run": min_run}

    return 0, {}


def measure_operations(
    spec: AlgorithmSpec,
    data: Sequence[Any],
    *,
    target: Any = None,
    include_sorting_before_search: bool = False,
) -> OperationCounts:
    """Section 3.5: Measure comparisons and data movements separately from timed runs."""
    if spec.task == TASK_SEARCHING:
        counter = _Counter()
        search_seq = sorted(data) if include_sorting_before_search else list(data)
        tracked_seq = [_TrackedValue(v, counter) for v in search_seq]
        tracked_target = _TrackedValue(target, counter)
        spec.callable_fn(tracked_seq, tracked_target)
        extra: dict[str, Any] = {}
        if include_sorting_before_search:
            sort_counter = _Counter()
            sorted([_TrackedValue(v, sort_counter) for v in data])
            extra["sort_comparisons"] = sort_counter.comparisons
            counter.comparisons += sort_counter.comparisons
        return OperationCounts(
            comparisons=counter.comparisons,
            data_movements=0,
            movement_definition=spec.movement_definition,
            extra=extra,
        )

    # Non-comparison integer sorting (Counting Sort, Radix Sort)
    if spec.key_domain == KEY_DOMAIN_INTEGER:
        moves, extra = _count_data_movements_for_sort(spec.key, data)
        return OperationCounts(
            comparisons=0,
            data_movements=moves,
            movement_definition=spec.movement_definition,
            extra=extra,
        )

    # Comparison-based and hybrid sorting: count key comparisons directly via member's exact code!
    counter = _Counter()
    tracked_list = [_TrackedValue(v, counter) for v in data]
    spec.callable_fn(tracked_list)
    moves, extra = _count_data_movements_for_sort(spec.key, data)
    return OperationCounts(
        comparisons=counter.comparisons,
        data_movements=moves,
        movement_definition=spec.movement_definition,
        extra=extra,
    )


def verify_algorithm_stability(spec: AlgorithmSpec) -> StabilityCheckResult:
    """Table 3.3 & AT-03: Empirical stability property check on adversarial duplicate keys."""
    if spec.task != "sorting":
        return StabilityCheckResult(
            algorithm=spec.key,
            declared_stable=spec.stable,
            empirically_stable=None,
            checked=False,
            note="Stability applies to sorting algorithms only.",
        )

    if spec.key_domain == KEY_DOMAIN_INTEGER:
        return StabilityCheckResult(
            algorithm=spec.key,
            declared_stable=spec.stable,
            empirically_stable=None,
            checked=False,
            note=(
                f"{spec.name} operates directly on primitive int values (non-comparison); "
                "keyed-record tie stability is documented from implementation structure."
            ),
        )

    adversarial_cases = [
        [2, 2, 1, 2, 1, 0, 2, 0, 1],
        [3, 1, 2, 3, 1, 2, 3, 1, 2, 0, 0, 3],
        [5, 4, 3, 2, 1] * 12,
        [i % 4 for i in range(80)],
        [7, 7, 7, 1, 7, 7, 2, 7, 0, 7] * 4,
    ]

    for case in adversarial_cases:
        records = [_StableRecord(key=v, original_index=idx) for idx, v in enumerate(case)]
        expected = sorted(records)
        actual = spec.callable_fn(list(records))
        if [(r.key, r.original_index) for r in actual] != [
            (r.key, r.original_index) for r in expected
        ]:
            return StabilityCheckResult(
                algorithm=spec.key,
                declared_stable=spec.stable,
                empirically_stable=False,
                checked=True,
                note="Observed equal-key order inversion on adversarial duplicate input.",
            )

    return StabilityCheckResult(
        algorithm=spec.key,
        declared_stable=spec.stable,
        empirically_stable=True,
        checked=True,
        note="Preserved original order of equal keys across all adversarial duplicate cases.",
    )
