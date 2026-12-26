from __future__ import annotations

import random
import unittest

from team_workbench.members import (
    AhmadMozaik,
    Husna,
    Kerem,
    Mahmoud,
    Mustafa,
    Nisa,
    Zoona,
)


class MemberClassesTests(unittest.TestCase):
    """Verify all 7 team member classes and their exact code boundaries."""

    def test_mahmoud_sorting_methods(self) -> None:
        m = Mahmoud()
        sample = [9, -2, 5, 5, 0, -10, 3, 1]
        expected = sorted(sample)
        self.assertEqual(m.selection_sort(sample), expected)
        self.assertEqual(m.bubble_sort(sample), expected)
        self.assertEqual(m.insertion_sort(sample), expected)
        self.assertEqual(m.cycle_sort(sample), expected)
        self.assertEqual(sample, [9, -2, 5, 5, 0, -10, 3, 1])

    def test_nisa_sorting_methods(self) -> None:
        n = Nisa()
        rng = random.Random(42)
        sample = [rng.randint(-100, 100) for _ in range(85)]
        expected = sorted(sample)
        self.assertEqual(n.merge_sort(sample), expected)
        self.assertEqual(n.heap_sort(sample), expected)
        self.assertEqual(n.quick_sort(sample), expected)
        self.assertEqual(n.three_way_merge_sort(sample), expected)

    def test_husna_only_submitted_methods(self) -> None:
        h = Husna()
        sample = [14, -7, 0, 14, -100, 3, 250, -7]
        expected = sorted(sample)
        self.assertEqual(h.counting_sort(sample), expected)
        self.assertEqual(h.radix_sort(sample), expected)
        self.assertFalse(hasattr(h, "bucket_sort"))
        self.assertFalse(hasattr(h, "pigeonhole_sort"))

    def test_kerem_introsort_timsort_and_python_reference(self) -> None:
        k = Kerem()
        rng = random.Random(573)
        datasets = [
            [],
            [42],
            [18, 5, 22, 14, 3, 19, 1, 12],
            [5, 10, 15, 3, 20, 18, 12, 8, 6, 7, 25, 2],
            list(range(120)),
            list(range(120, 0, -1)),
            [rng.randint(-50, 50) for _ in range(250)],
        ]
        for data in datasets:
            expected = sorted(data)
            self.assertEqual(k.introsort(data), expected)
            self.assertEqual(k.timsort(data), expected)
            comp = k.compare_with_python_reference(data)
            self.assertTrue(comp["introsort_matches_python"])
            self.assertTrue(comp["timsort_matches_python"])
            self.assertTrue(comp["timsort_stability_matches_python"])

        # Explicit heapsort fallback check in IntroSort
        self.assertEqual(k.introsort([9, 3, 7, 1, 8, 2, 6, 4, 5], threshold=2, max_depth=0), [1, 2, 3, 4, 5, 6, 7, 8, 9])

    def test_mustafa_search_methods(self) -> None:
        ms = Mustafa()
        unsorted_data = [10, 4, 7, 4, 19]
        self.assertEqual(ms.linear_search(unsorted_data, 4), 1)
        self.assertEqual(ms.linear_search(unsorted_data, 99), -1)

        sorted_data = [1, 3, 5, 7, 9, 11]
        self.assertEqual(ms.binary_search(sorted_data, 7), 3)
        self.assertEqual(ms.binary_search(sorted_data, 6), -1)

    def test_ahmad_mozaik_aburas_search_exact_code(self) -> None:
        am = AhmadMozaik()
        for size in (1, 7, 20, 21, 22, 30):
            data = [i * 10 for i in range(size)]
            for idx, target in enumerate(data):
                self.assertEqual(am.aburas_search(data, target), idx)
            self.assertEqual(am.aburas_search(data, -999), -1)
        self.assertEqual(am.aburas_search([], 5), -1)
        # First occurrence on duplicate
        self.assertEqual(am.aburas_search([5, 2, 8, 2, 9, 2], 2), 1)

    def test_zoona_topic_only_no_sorting_algorithms(self) -> None:
        z = Zoona()
        # Zoona must NOT contain insertion_sort or counting_sort implementations
        self.assertFalse(hasattr(z, "insertion_sort"))
        self.assertFalse(hasattr(z, "counting_sort"))

        # Uses Mahmoud's insertion_sort and Husna's counting_sort by default
        self.assertEqual(z.algorithms["insertion"].__self__.__class__, Mahmoud)
        self.assertEqual(z.algorithms["counting"].__self__.__class__, Husna)

        datasets = {
            "tiny": [5, 1, 4, 2, 3],
            "bounded": [i % 50 for i in range(120)],
            "wide": [i * 100 for i in range(50)],
        }
        self.assertEqual(z.features(datasets["tiny"]), (5, 5))
        self.assertEqual(z.recommend(15, 5000), "insertion")
        self.assertEqual(z.recommend(200, 500), "counting")
        self.assertEqual(z.recommend(200, 5000), "other")

        times = z.compare_times(datasets, repeats=2)
        self.assertIn("tiny", times)
        self.assertIn("insertion", times["tiny"])
        self.assertIn("counting", times["tiny"])

        eval_res = z.recommender_eval(datasets, repeats=2)
        self.assertEqual(len(eval_res["rows"]), 3)
        self.assertIsNotNone(eval_res["accuracy"])

        dbl = z.doubling_check(Mahmoud().insertion_sort, list(range(30, 0, -1)), list(range(60, 0, -1)), expected=4.0, repeats=2)
        self.assertGreater(dbl["ratio"], 0.0)


if __name__ == "__main__":
    unittest.main()
