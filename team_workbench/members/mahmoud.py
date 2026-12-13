from __future__ import annotations


class Mahmoud:
    """Mahmoud Mohamed Mahmoud Fouad AHMED — Simple comparison-based sorting algorithms."""

    member_name = "Mahmoud Mohamed Mahmoud Fouad AHMED"
    student_id = "254328901"

    def selection_sort(self, data):
        items = list(data)
        n = len(items)

        for i in range(n - 1):
            min_index = i
            for j in range(i + 1, n):
                if items[j] < items[min_index]:
                    min_index = j

            if min_index != i:
                items[i], items[min_index] = items[min_index], items[i]

        return items

    def bubble_sort(self, data):
        items = list(data)
        n = len(items)

        for i in range(n - 1):
            swapped = False

            for j in range(n - 1 - i):
                if items[j] > items[j + 1]:
                    items[j], items[j + 1] = items[j + 1], items[j]
                    swapped = True

            if not swapped:
                break

        return items

    def insertion_sort(self, data):
        items = list(data)

        for i in range(1, len(items)):
            current = items[i]
            j = i - 1

            while j >= 0 and items[j] > current:
                items[j + 1] = items[j]
                j -= 1

            items[j + 1] = current

        return items

    def cycle_sort(self, data):
        items = list(data)
        n = len(items)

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

        return items
