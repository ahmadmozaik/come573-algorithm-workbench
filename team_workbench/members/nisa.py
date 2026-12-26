from __future__ import annotations


class Nisa:
    """Nisa Nur AVCI — Efficient comparison-based sorting algorithms."""

    member_name = "Nisa Nur AVCI"
    student_id = "254308006"

    def merge_sort(self, data):
        """Return a new sorted list using stable top-down merge sort."""
        items = list(data)
        buffer = items.copy()

        def sort(lo, hi):
            if hi - lo < 2:
                return
            mid = (lo + hi) // 2
            sort(lo, mid)
            sort(mid, hi)
            i, j = lo, mid
            for k in range(lo, hi):
                if i < mid and (j == hi or not items[j] < items[i]):
                    buffer[k] = items[i]
                    i += 1
                else:
                    buffer[k] = items[j]
                    j += 1
            items[lo:hi] = buffer[lo:hi]

        sort(0, len(items))
        return items

    def heap_sort(self, data):
        """Return a new sorted list using a binary max-heap."""
        items = list(data)
        n = len(items)

        def sift_down(root, end):
            while 2 * root + 1 < end:
                child = 2 * root + 1
                if child + 1 < end and items[child] < items[child + 1]:
                    child += 1
                if not items[root] < items[child]:
                    break
                items[root], items[child] = items[child], items[root]
                root = child

        for root in range(n // 2 - 1, -1, -1):
            sift_down(root, n)
        for end in range(n - 1, 0, -1):
            items[0], items[end] = items[end], items[0]
            sift_down(0, end)
        return items

    def quick_sort(self, data):
        """Return a new sorted list using iterative three-way quicksort."""
        items = list(data)
        stack = [(0, len(items) - 1)]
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
                        lt += 1
                        i += 1
                    elif pivot < items[i]:
                        items[i], items[gt] = items[gt], items[i]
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
        return items

    def three_way_merge_sort(self, data):
        """Return a new sorted list using stable three-way merge sort."""
        items = list(data)
        buffer = items.copy()

        def sort(lo, hi):
            n = hi - lo
            if n < 2:
                return
            mid1 = lo + (n + 2) // 3
            mid2 = lo + (2 * n + 2) // 3
            sort(lo, mid1)
            sort(mid1, mid2)
            sort(mid2, hi)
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
            items[lo:hi] = buffer[lo:hi]

        sort(0, len(items))
        return items
