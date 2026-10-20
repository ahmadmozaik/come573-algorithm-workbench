from __future__ import annotations

from pathlib import Path
import random
import tempfile
import unittest
from typing import Any

from algorithm_workbench.algorithms.sorting import (
    INTROSORT_METADATA,
    PYTHON_REFERENCE_METADATA,
    TIMSORT_METADATA,
    IntroSort,
    TimSort,
    compare_with_python_reference,
    compute_max_depth,
    compute_min_run,
    export_comparison_results,
    introsort,
    python_reference_sort,
    run_reference_benchmark_suite,
    timsort,
)


class IntroSortTests(unittest.TestCase):
    def test_metadata_properties(self) -> None:
        self.assertEqual(INTROSORT_METADATA.name, "IntroSort")
        self.assertEqual(INTROSORT_METADATA.category, "hybrid_sorting")
        self.assertEqual(INTROSORT_METADATA.best_time, "O(n log n)")
        self.assertEqual(INTROSORT_METADATA.average_time, "O(n log n)")
        self.assertEqual(INTROSORT_METADATA.worst_time, "O(n log n)")
        self.assertEqual(INTROSORT_METADATA.auxiliary_space, "O(log n)")
        self.assertFalse(INTROSORT_METADATA.stable)
        self.assertTrue(INTROSORT_METADATA.in_place)

    def test_empty_and_single_element_inputs(self) -> None:
        empty_res = introsort([])
        self.assertEqual(empty_res.output, [])
        self.assertEqual(empty_res.metrics.comparisons, 0)
        self.assertEqual(empty_res.metrics.swaps, 0)

        single_res = introsort([42])
        self.assertEqual(single_res.output, [42])
        self.assertEqual(single_res.metrics.comparisons, 0)

    def test_walkthrough_eight_element_example(self) -> None:
        xs = [18, 5, 22, 14, 3, 19, 1, 12]
        result = introsort(xs, threshold=2, max_depth=1)

        self.assertEqual(result.output, [1, 3, 5, 12, 14, 18, 19, 22])
        self.assertGreaterEqual(int(result.metrics.extra["quicksort_partitions"]), 1)
        self.assertGreaterEqual(int(result.metrics.extra["heapsort_fallbacks"]), 1)
        self.assertEqual(int(result.metrics.extra["insertion_sort_passes"]), 1)
        self.assertGreater(result.metrics.comparisons, 0)

    def test_heapsort_fallback_when_max_depth_is_zero(self) -> None:
        data = [29, 10, 14, 37, 13, 2, 19, 8, 25, 1]
        result = introsort(data, threshold=2, max_depth=0)

        self.assertEqual(result.output, sorted(data))
        self.assertEqual(int(result.metrics.extra["quicksort_partitions"]), 0)
        self.assertEqual(int(result.metrics.extra["heapsort_fallbacks"]), 1)

    def test_duplicates_negatives_and_all_equal(self) -> None:
        for dataset in [
            [7] * 64,
            [0, -1, 5, -1, 0, -10, 5, 3, -10],
            [i % 3 for i in range(100)],
            [-50, -50, 0, 0, 50, 50],
        ]:
            with self.subTest(dataset=dataset[:6]):
                result = introsort(dataset, threshold=4)
                self.assertEqual(result.output, sorted(dataset))

    def test_sorted_reverse_and_random_distributions(self) -> None:
        rng = random.Random(573)
        distributions = [
            list(range(120)),
            list(range(120, 0, -1)),
            [rng.randint(-500, 500) for _ in range(200)],
            list(range(60)) + list(range(60, 0, -1)),
        ]
        for data in distributions:
            result = introsort(data)
            self.assertEqual(result.output, sorted(data))
            self.assertIsNotNone(result.elapsed_seconds)

    def test_in_place_flag_and_class_interface(self) -> None:
        original = [9, 4, 1, 7, 3]
        res_copy = introsort(original, in_place=False)
        self.assertEqual(original, [9, 4, 1, 7, 3])
        self.assertEqual(res_copy.output, [1, 3, 4, 7, 9])

        sorter = IntroSort[int](threshold=8)
        res_in_place = sorter(original, in_place=True)
        self.assertIs(res_in_place.output, original)
        self.assertEqual(original, [1, 3, 4, 7, 9])

    def test_invalid_inputs_raise_errors(self) -> None:
        bad_input: Any = "not-a-list-of-elements"
        mixed_input: list[Any] = [1, "incompatible"]
        with self.assertRaises(TypeError):
            introsort(bad_input)
        with self.assertRaises(ValueError):
            introsort([1, 2, 3], threshold=0)
        with self.assertRaises(ValueError):
            introsort([1, 2, 3], max_depth=-1)
        with self.assertRaises(TypeError):
            introsort(mixed_input)

    def test_compute_max_depth(self) -> None:
        self.assertEqual(compute_max_depth(0), 0)
        self.assertEqual(compute_max_depth(1), 0)
        self.assertEqual(compute_max_depth(8), 6)
        self.assertEqual(compute_max_depth(16), 8)


class TimSortTests(unittest.TestCase):
    def test_metadata_properties(self) -> None:
        self.assertEqual(TIMSORT_METADATA.name, "TimSort")
        self.assertEqual(TIMSORT_METADATA.category, "hybrid_sorting")
        self.assertEqual(TIMSORT_METADATA.best_time, "O(n)")
        self.assertEqual(TIMSORT_METADATA.average_time, "O(n log n)")
        self.assertEqual(TIMSORT_METADATA.worst_time, "O(n log n)")
        self.assertEqual(TIMSORT_METADATA.auxiliary_space, "O(n)")
        self.assertTrue(TIMSORT_METADATA.stable)
        self.assertFalse(TIMSORT_METADATA.in_place)

    def test_empty_and_single_element_inputs(self) -> None:
        empty_res = timsort([])
        self.assertEqual(empty_res.output, [])
        self.assertEqual(empty_res.metrics.comparisons, 0)

        single_res = timsort([99])
        self.assertEqual(single_res.output, [99])
        self.assertEqual(single_res.metrics.comparisons, 0)

    def test_walkthrough_twelve_element_example(self) -> None:
        data = [5, 10, 15, 3, 20, 18, 12, 8, 6, 7, 25, 2]
        result = timsort(data, min_run=4, min_gallop=3)

        self.assertEqual(result.output, [2, 3, 5, 6, 7, 8, 10, 12, 15, 18, 20, 25])
        self.assertEqual(int(result.metrics.extra["natural_runs_detected"]), 3)
        self.assertEqual(int(result.metrics.extra["reversed_runs"]), 1)
        self.assertEqual(int(result.metrics.extra["runs_extended"]), 2)
        self.assertEqual(int(result.metrics.extra["merges_performed"]), 2)
        self.assertGreaterEqual(int(result.metrics.extra["gallop_activations"]), 1)
        self.assertGreaterEqual(int(result.metrics.extra["galloped_elements"]), 3)

    def test_adaptive_linear_behavior_on_sorted_and_reverse_sorted(self) -> None:
        ascending = list(range(100))
        asc_res = timsort(ascending)
        self.assertEqual(asc_res.output, ascending)
        self.assertEqual(asc_res.metrics.comparisons, 99)
        self.assertEqual(int(asc_res.metrics.extra["merges_performed"]), 0)
        self.assertEqual(int(asc_res.metrics.extra["max_aux_buffer_size"]), 0)

        descending = list(reversed(ascending))
        desc_res = timsort(descending)
        self.assertEqual(desc_res.output, ascending)
        self.assertEqual(desc_res.metrics.comparisons, 99)
        self.assertEqual(int(desc_res.metrics.extra["reversed_runs"]), 1)
        self.assertEqual(int(desc_res.metrics.extra["merges_performed"]), 0)

    def test_staircase_and_random_distributions(self) -> None:
        rng = random.Random(2026)
        staircase: list[int] = []
        for block in range(8):
            staircase.extend(range(block * 50, block * 50 + 40))
        rng.shuffle(staircase)

        res_random = timsort(staircase, min_run=16, min_gallop=4)
        self.assertEqual(res_random.output, sorted(staircase))

        disjoint_runs = list(range(100, 150)) + list(range(0, 50))
        res_gallop = timsort(disjoint_runs, min_run=16, min_gallop=3)
        self.assertEqual(res_gallop.output, list(range(0, 50)) + list(range(100, 150)))
        self.assertGreaterEqual(int(res_gallop.metrics.extra["gallop_activations"]), 1)

    def test_in_place_flag_and_class_interface(self) -> None:
        original = [12, 4, 8, 1, 9]
        res_copy = timsort(original, in_place=False)
        self.assertEqual(original, [12, 4, 8, 1, 9])
        self.assertEqual(res_copy.output, [1, 4, 8, 9, 12])

        sorter = TimSort[int](min_run=4, min_gallop=5)
        res_in_place = sorter(original, in_place=True)
        self.assertIs(res_in_place.output, original)
        self.assertEqual(original, [1, 4, 8, 9, 12])

    def test_invalid_inputs_raise_errors(self) -> None:
        bad_input: Any = b"bytes-input"
        mixed_input: list[Any] = [1, "incompatible"]
        with self.assertRaises(TypeError):
            timsort(bad_input)
        with self.assertRaises(ValueError):
            timsort([1, 2, 3], min_run=0)
        with self.assertRaises(ValueError):
            timsort([1, 2, 3], min_gallop=0)
        with self.assertRaises(TypeError):
            timsort(mixed_input)

    def test_compute_min_run(self) -> None:
        self.assertEqual(compute_min_run(0), 0)
        self.assertEqual(compute_min_run(12), 12)
        self.assertTrue(16 <= compute_min_run(100) <= 32)


class ReferenceComparisonTests(unittest.TestCase):
    def test_reference_metadata_and_comparison_counting(self) -> None:
        self.assertTrue(PYTHON_REFERENCE_METADATA.stable)
        res = python_reference_sort([5, 1, 4, 2, 3])
        self.assertEqual(res.output, [1, 2, 3, 4, 5])
        self.assertGreater(res.metrics.comparisons, 0)

    def test_compare_with_python_reference_across_patterns(self) -> None:
        rng = random.Random(42)
        patterns = [
            [],
            [1],
            [5, 5, 5, 5, 5],
            [rng.randint(0, 15) for _ in range(180)],
            list(range(150)),
            list(range(150, 0, -1)),
            [rng.randint(-1000, 1000) for _ in range(250)],
        ]
        for dataset in patterns:
            with self.subTest(size=len(dataset)):
                report = compare_with_python_reference(dataset)
                self.assertTrue(report.introsort_matches_reference)
                self.assertTrue(report.timsort_matches_reference)
                self.assertTrue(report.timsort_preserves_reference_stability)

    def test_export_comparison_results_writes_files(self) -> None:
        rows = run_reference_benchmark_suite(sizes=(50,), patterns=("sorted", "random"))
        self.assertEqual(len(rows), 6)

        with tempfile.TemporaryDirectory() as tmp_dir:
            saved = export_comparison_results(rows, output_dir=Path(tmp_dir))
            self.assertTrue(saved["csv"].is_file())
            self.assertTrue(saved["json"].is_file())
            self.assertTrue(saved["markdown"].is_file())


if __name__ == "__main__":
    unittest.main()
