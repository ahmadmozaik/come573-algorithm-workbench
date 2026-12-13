from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence


class Kerem:
    """Kerem HÜZMELİ — Hybrid and adaptive sorting algorithms (IntroSort and TimSort)."""

    member_name = "Kerem HÜZMELİ"
    student_id = "254308001"

    DEFAULT_INTROSORT_THRESHOLD = 16
    DEFAULT_TIMSORT_MIN_MERGE = 32
    DEFAULT_TIMSORT_MIN_GALLOP = 7

    @staticmethod
    def compute_max_depth(n: int) -> int:
        if n <= 1:
            return 0
        return 2 * (n.bit_length() - 1)

    @staticmethod
    def compute_min_run(n: int, min_merge: int = 32) -> int:
        if n < 0:
            raise ValueError("n must be non-negative.")
        if min_merge < 1:
            raise ValueError("min_merge must be at least 1.")
        r = 0
        while n >= min_merge:
            r |= n & 1
            n >>= 1
        return n + r

    def introsort(
        self,
        data,
        *,
        threshold: int = DEFAULT_INTROSORT_THRESHOLD,
        max_depth: int | None = None,
    ) -> list[Any]:
        """Return a new sorted list using IntroSort (QuickSort + HeapSort + Insertion Sort)."""
        if threshold < 1:
            raise ValueError("threshold must be at least 1.")
        if max_depth is not None and max_depth < 0:
            raise ValueError("max_depth must be non-negative.")

        items = list(data)
        n = len(items)
        if n <= 1:
            return items

        depth_limit = self.compute_max_depth(n) if max_depth is None else max_depth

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
            mid = lo + (hi - lo - 1) // 2
            pivot = median_of_three(lo, mid, hi - 1)
            i = lo
            j = hi - 1
            while True:
                while i <= j and items[i] < pivot:
                    i += 1
                while i <= j and not (items[j] < pivot):
                    j -= 1
                if i < j:
                    items[i], items[j] = items[j], items[i]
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
                return lo + 1
            return i

        def sift_down(base: int, root: int, heap_size: int) -> None:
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
                root = largest

        def heapsort_slice(lo: int, hi: int) -> None:
            size = hi - lo
            if size <= 1:
                return
            for start in range((size // 2) - 1, -1, -1):
                sift_down(lo, start, size)
            for end in range(size - 1, 0, -1):
                items[lo], items[lo + end] = items[lo + end], items[lo]
                sift_down(lo, 0, end)

        def insertion_sort_range(lo: int, hi: int) -> None:
            for i in range(lo + 1, hi):
                key = items[i]
                j = i - 1
                while j >= lo and key < items[j]:
                    items[j + 1] = items[j]
                    j -= 1
                items[j + 1] = key

        def introsort_aux(lo: int, hi: int, remaining_depth: int) -> None:
            while hi - lo > threshold:
                if remaining_depth == 0:
                    heapsort_slice(lo, hi)
                    return
                remaining_depth -= 1
                cut = partition(lo, hi)
                if cut - lo < hi - cut:
                    introsort_aux(lo, cut, remaining_depth)
                    lo = cut
                else:
                    introsort_aux(cut, hi, remaining_depth)
                    hi = cut

        introsort_aux(0, n, depth_limit)
        insertion_sort_range(0, n)
        return items

    def timsort(
        self,
        data,
        *,
        min_run: int | None = None,
        min_gallop: int = DEFAULT_TIMSORT_MIN_GALLOP,
    ) -> list[Any]:
        """Return a new sorted list using stable, adaptive TimSort with Galloping Mode."""
        if min_run is not None and min_run < 1:
            raise ValueError("min_run must be at least 1.")
        if min_gallop < 1:
            raise ValueError("min_gallop must be at least 1.")

        items = list(data)
        n = len(items)
        if n <= 1:
            return items

        effective_min_run = (
            self.compute_min_run(n, self.DEFAULT_TIMSORT_MIN_MERGE)
            if min_run is None
            else min_run
        )

        def reverse_slice(lo: int, hi: int) -> None:
            i, j = lo, hi - 1
            while i < j:
                items[i], items[j] = items[j], items[i]
                i += 1
                j -= 1

        def count_run_and_make_ascending(lo: int, hi: int) -> int:
            run_hi = lo + 1
            if run_hi == hi:
                return 1
            if items[run_hi] < items[lo]:
                run_hi += 1
                while run_hi < hi and items[run_hi] < items[run_hi - 1]:
                    run_hi += 1
                reverse_slice(lo, run_hi)
            else:
                run_hi += 1
                while run_hi < hi and not (items[run_hi] < items[run_hi - 1]):
                    run_hi += 1
            return run_hi - lo

        def insertion_sort_extend(lo: int, hi: int, start: int) -> None:
            if start <= lo:
                start = lo + 1
            for i in range(start, hi):
                pivot = items[i]
                j = i - 1
                while j >= lo and pivot < items[j]:
                    items[j + 1] = items[j]
                    j -= 1
                items[j + 1] = pivot

        def gallop_right(key, seq: list[Any], base: int, length: int) -> int:
            if length <= 0 or key < seq[base]:
                return 0
            last_ofs = 0
            ofs = 1
            while ofs < length and not (key < seq[base + ofs]):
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
                if key < seq[base + mid]:
                    right = mid
                else:
                    left = mid + 1
            return right

        def gallop_left(key, seq: list[Any], base: int, length: int) -> int:
            if length <= 0 or not (seq[base] < key):
                return 0
            last_ofs = 0
            ofs = 1
            while ofs < length and seq[base + ofs] < key:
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
                if seq[base + mid] < key:
                    left = mid + 1
                else:
                    right = mid
            return right

        def merge_runs(base1: int, len1: int, base2: int, len2: int) -> None:
            left_buf = items[base1 : base1 + len1]
            right_buf = items[base2 : base2 + len2]
            i = 0
            j = 0
            dest = base1
            left_wins = 0
            right_wins = 0

            while i < len1 and j < len2:
                if right_buf[j] < left_buf[i]:
                    items[dest] = right_buf[j]
                    j += 1
                    right_wins += 1
                    left_wins = 0
                else:
                    items[dest] = left_buf[i]
                    i += 1
                    left_wins += 1
                    right_wins = 0
                dest += 1

                if (left_wins >= min_gallop or right_wins >= min_gallop) and i < len1 and j < len2:
                    while i < len1 and j < len2:
                        if left_wins >= min_gallop:
                            c1 = gallop_right(right_buf[j], left_buf, i, len1 - i)
                            if c1 > 0:
                                items[dest : dest + c1] = left_buf[i : i + c1]
                                dest += c1
                                i += c1
                            if i >= len1:
                                break
                            items[dest] = right_buf[j]
                            dest += 1
                            j += 1
                            left_wins = 0
                            right_wins = 1
                            if c1 < min_gallop:
                                break
                        else:
                            c2 = gallop_left(left_buf[i], right_buf, j, len2 - j)
                            if c2 > 0:
                                items[dest : dest + c2] = right_buf[j : j + c2]
                                dest += c2
                                j += c2
                            if j >= len2:
                                break
                            items[dest] = left_buf[i]
                            dest += 1
                            i += 1
                            right_wins = 0
                            left_wins = 1
                            if c2 < min_gallop:
                                break

            if i < len1:
                items[dest : dest + (len1 - i)] = left_buf[i:len1]
            elif j < len2:
                items[dest : dest + (len2 - j)] = right_buf[j:len2]

        stack: list[tuple[int, int]] = []

        def merge_at(idx: int) -> None:
            b1, l1 = stack[idx]
            b2, l2 = stack[idx + 1]
            merge_runs(b1, l1, b2, l2)
            stack[idx] = (b1, l1 + l2)
            del stack[idx + 1]

        def merge_collapse() -> None:
            while len(stack) > 1:
                k = len(stack) - 2
                if (
                    k > 0 and stack[k - 1][1] <= stack[k][1] + stack[k + 1][1]
                ) or (
                    k > 1 and stack[k - 2][1] <= stack[k - 1][1] + stack[k][1]
                ):
                    if stack[k - 1][1] < stack[k + 1][1]:
                        k -= 1
                    merge_at(k)
                elif stack[k][1] <= stack[k + 1][1]:
                    merge_at(k)
                else:
                    break

        low = 0
        remaining = n
        while remaining > 0:
            run_len = count_run_and_make_ascending(low, n)
            force_len = min(remaining, effective_min_run)
            if run_len < force_len:
                insertion_sort_extend(low, low + force_len, low + run_len)
                run_len = force_len
            stack.append((low, run_len))
            merge_collapse()
            low += run_len
            remaining -= run_len

        while len(stack) > 1:
            k = len(stack) - 2
            if k > 0 and stack[k - 1][1] < stack[k + 1][1]:
                k -= 1
            merge_at(k)

        return items

    def compare_with_python_reference(self, data: Sequence[Any]) -> dict[str, Any]:
        """Compare Kerem's IntroSort & TimSort with Python's built-in sorted()."""

        @dataclass(frozen=True)
        class _Keyed:
            key: Any
            index: int

            def __lt__(self, other: _Keyed) -> bool:
                return bool(self.key < other.key)

        reference_out = sorted(data)
        introsort_out = self.introsort(data)
        timsort_out = self.timsort(data)

        tagged = [_Keyed(v, idx) for idx, v in enumerate(data)]
        timsort_tagged = self.timsort(tagged)
        ref_tagged = sorted(tagged)
        stable_matches = [(x.key, x.index) for x in timsort_tagged] == [
            (x.key, x.index) for x in ref_tagged
        ]

        return {
            "size": len(data),
            "introsort_matches_python": introsort_out == reference_out,
            "timsort_matches_python": timsort_out == reference_out,
            "timsort_stability_matches_python": stable_matches,
        }
