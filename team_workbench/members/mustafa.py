from __future__ import annotations


class Mustafa:
    """Mustafa Sami KORKMAZ — Classical array search algorithms."""

    member_name = "Mustafa Sami KORKMAZ"
    student_id = "264328001"

    def linear_search(self, data, target):
        """
        Performs a linear search to find the target in the data list.
        Returns the index of the target, or -1 if not found.
        """
        for index, value in enumerate(data):
            if value == target:
                return index
        return -1

    def binary_search(self, data, target):
        """
        Performs an iterative binary search to find the target in a sorted data list.
        Returns the index of the target, or -1 if not found.
        Using an iterative approach ensures we easily handle very large lists without recursion limits.
        """
        low = 0
        high = len(data) - 1

        while low <= high:
            mid = (low + high) // 2
            if data[mid] == target:
                return mid
            elif data[mid] < target:
                low = mid + 1
            else:
                high = mid - 1

        return -1
