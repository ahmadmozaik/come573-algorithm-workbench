from __future__ import annotations


class Husna:
    """Husna ALIZADEH — Non-comparison sorting algorithms (Counting Sort and Radix Sort)."""

    member_name = "Husna ALIZADEH"
    student_id = "264328902"

    def counting_sort(self, data):
        """
        Return a new list containing the integers in data in ascending order.

        Counting Sort counts how many times each value occurs in the input range.
        Supports negative integers and does not modify the original list.
        """
        if not data:
            return []

        minimum = min(data)
        maximum = max(data)
        counts = [0] * (maximum - minimum + 1)

        for value in data:
            counts[value - minimum] += 1

        result = []
        for index, count in enumerate(counts):
            value = index + minimum
            result.extend([value] * count)

        return result

    def radix_sort(self, data):
        """
        Return a new list containing the integers in data in ascending order.

        This is a stable least-significant-digit (LSD) Radix Sort. Each digit
        position is processed using a counting-based distribution pass.
        Negative and non-negative integers are handled separately.
        The original input list is not modified.
        """
        if not data:
            return []

        def sort_non_negative(values):
            values = list(values)
            if not values:
                return []

            exponent = 1
            largest = max(values)

            while largest // exponent > 0:
                counts = [0] * 10
                output = [0] * len(values)

                for value in values:
                    digit = (value // exponent) % 10
                    counts[digit] += 1

                for index in range(1, 10):
                    counts[index] += counts[index - 1]

                for index in range(len(values) - 1, -1, -1):
                    value = values[index]
                    digit = (value // exponent) % 10
                    counts[digit] -= 1
                    output[counts[digit]] = value

                values = output
                exponent *= 10

            return values

        negatives = [-value for value in data if value < 0]
        non_negatives = [value for value in data if value >= 0]

        sorted_negatives = sort_non_negative(negatives)
        sorted_non_negatives = sort_non_negative(non_negatives)

        result = [-value for value in reversed(sorted_negatives)]
        result.extend(sorted_non_negatives)
        return result
