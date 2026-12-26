from __future__ import annotations

from dataclasses import replace
import unittest

from team_workbench.controller import WorkbenchController
from team_workbench.datasets import DIST_ALREADY_SORTED, DIST_UNIFORM_RANDOM, generate_dataset
from team_workbench.gui.analysis import (
    CONSTANT,
    EXPONENTIAL,
    LINEAR,
    LINEARITHMIC,
    LOGARITHMIC,
    QUADRATIC,
    THEORY_CLASSES,
    ZOONA_OWN_LIST,
    AnalysisRequest,
    GrowthPoint,
    GrowthSeries,
    GrowthStudy,
    class_cost,
    expected_ratio,
    extrapolate,
    fill_estimates,
    fitted_exponent,
    growth_class,
    growth_sizes,
    run_analysis,
    zoona_study_from_suite,
)
from team_workbench.gui.charts import box_stats
from team_workbench.models import TASK_SEARCHING, TASK_SORTING, Constraints, ExperimentConfig


class GrowthHelpersTest(unittest.TestCase):
    def setUp(self) -> None:
        self.controller = WorkbenchController()

    def test_growth_class_follows_the_average_case(self) -> None:
        registry = self.controller.registry
        self.assertIs(growth_class(registry.get("bubble_sort")), QUADRATIC)
        self.assertIs(growth_class(registry.get("merge_sort")), LINEARITHMIC)
        self.assertIs(growth_class(registry.get("counting_sort")), LINEAR)
        self.assertIs(growth_class(registry.get("linear_search")), LINEAR)
        self.assertIs(growth_class(registry.get("binary_search")), LOGARITHMIC)

    def test_growth_sizes_are_evenly_spaced_and_never_exceed_the_chosen_size(self) -> None:
        self.assertEqual(growth_sizes(1_000), [100, 200, 300, 400, 500, 600, 700, 800, 900, 1_000])
        self.assertEqual(growth_sizes(1_000_000)[0], 100_000)
        self.assertEqual(max(growth_sizes(1_000_000)), 1_000_000)
        self.assertEqual(growth_sizes(25), [2, 5, 8, 10, 12, 15, 18, 20, 22, 25])
        self.assertEqual(growth_sizes(4), [2, 3, 4])
        self.assertEqual(growth_sizes(2), [2])

    def test_six_theory_classes_in_growth_order(self) -> None:
        self.assertEqual(
            [cls.short for cls in THEORY_CLASSES],
            ["O(1)", "O(log n)", "O(n)", "O(n log n)", "O(n²)", "O(2ⁿ)"],
        )
        self.assertEqual(len({cls.slot for cls in THEORY_CLASSES}), 6)
        costs = [class_cost(cls, 16) for cls in THEORY_CLASSES]
        self.assertEqual(costs, [1.0, 4.0, 16.0, 64.0, 256.0, 65536.0])
        self.assertEqual(class_cost(CONSTANT, 1_000_000), 1.0)
        self.assertEqual(class_cost(EXPONENTIAL, 10), 1024.0)

    def test_expected_ratio_and_fitted_exponent(self) -> None:
        self.assertAlmostEqual(expected_ratio(QUADRATIC, 1_000, 10_000), 100.0)
        self.assertAlmostEqual(expected_ratio(LINEAR, 1_000, 10_000), 10.0)
        self.assertAlmostEqual(expected_ratio(LINEARITHMIC, 1_024, 2_048), 2.0 * 11 / 10)
        self.assertIsNone(expected_ratio(QUADRATIC, 100, 100))
        squares = [(float(n), float(n * n)) for n in (10, 20, 40, 80)]
        self.assertAlmostEqual(fitted_exponent(squares), 2.0)
        self.assertIsNone(fitted_exponent([(10.0, 5.0)]))

    def test_estimates_continue_the_measured_trend(self) -> None:
        measured = [GrowthPoint(100, 1.0), GrowthPoint(1_000, 100.0)]
        self.assertAlmostEqual(extrapolate(measured, LINEAR, 10_000), 10_000.0)
        self.assertAlmostEqual(extrapolate(measured[:1], QUADRATIC, 1_000), 100.0)
        self.assertEqual(extrapolate([GrowthPoint(100, 0.0)], QUADRATIC, 1_000), 0.0)

        study = GrowthStudy(sizes=(100, 1_000, 10_000), main_size=1_000, limit_seconds=1.0)
        study.series["slow"] = GrowthSeries("slow")
        study.series["slow"].add("time", 100, 1.0)
        study.series["slow"].add("time", 1_000, 100.0)
        study.series["blocked"] = GrowthSeries("blocked", stopped=True)
        study.series["blocked"].add("time", 100, 1.0)
        fill_estimates(study, {"slow": QUADRATIC, "blocked": QUADRATIC})
        slow = study.points("slow", "time")
        self.assertEqual([(p.size, p.estimated) for p in slow], [(100, False), (1_000, False), (10_000, True)])
        self.assertAlmostEqual(slow[-1].value, 10_000.0)
        self.assertEqual(len(study.points("blocked", "time")), 1)

    def test_box_stats_matches_the_engine_quartile_rule(self) -> None:
        stats = box_stats([1, 2, 3, 4, 5, 6, 7, 100])
        assert stats is not None
        self.assertEqual((stats.q1, stats.median, stats.q3), (2.5, 4.5, 6.5))
        self.assertEqual(stats.whisker_high, 7)
        self.assertEqual(stats.outliers, (100.0,))
        self.assertIsNone(box_stats([]))
        single = box_stats([3])
        assert single is not None
        self.assertEqual((single.q1, single.median, single.q3, single.spread), (3.0, 3.0, 3.0, 0.0))


class RunAnalysisTest(unittest.TestCase):
    def setUp(self) -> None:
        self.controller = WorkbenchController()

    def _request(
        self,
        distribution: str,
        size: int,
        keys: tuple[str, ...] = ("insertion_sort", "merge_sort", "timsort"),
        limit: float | None = 5.0,
    ) -> AnalysisRequest:
        return AnalysisRequest(
            task=TASK_SORTING,
            dataset=generate_dataset(distribution, size, seed=573),
            distribution=distribution,
            seed=573,
            algorithm_keys=keys,
            target_mode="middle",
            config=ExperimentConfig(warmup_runs=0, repetitions=2, measure_memory=False),
            constraints=Constraints(max_key_range=50_000_000),
            time_limit_seconds=limit,
        )

    def test_every_algorithm_has_a_point_at_every_size(self) -> None:
        progress: list[tuple[int, int]] = []
        payload = run_analysis(
            self.controller,
            self._request(DIST_UNIFORM_RANDOM, 100),
            lambda done, total, _message: progress.append((done, total)),
            lambda: False,
        )
        study = payload["growth"]
        self.assertEqual(study.sizes, tuple(range(10, 101, 10)))
        self.assertEqual(study.main_size, 100)
        for key in ("insertion_sort", "merge_sort", "timsort"):
            points = study.points(key, "time")
            self.assertEqual([point.size for point in points], list(study.sizes), key)
            self.assertFalse(any(point.estimated for point in points))
            self.assertTrue(all(point.value > 0 for point in points))
            self.assertEqual(len(study.points(key, "comparisons")), 10)
        slow = study.points("insertion_sort", "comparisons")
        self.assertGreater(slow[-1].value, 4 * slow[2].value)
        samples = payload["operation_samples"]["insertion_sort"]["comparisons"]
        self.assertGreater(len(set(samples)), 1)
        self.assertIsNotNone(payload["zoona"])
        self.assertEqual(progress[-1], (1000, 1000))
        self.assertEqual([done for done, _ in progress], sorted(done for done, _ in progress))

    def test_algorithm_over_the_limit_at_the_chosen_size_is_reported_not_run(self) -> None:
        payload = run_analysis(
            self.controller,
            self._request(DIST_UNIFORM_RANDOM, 10_000, keys=("bubble_sort", "timsort"), limit=0.3),
            None,
            lambda: False,
        )
        aggregates = {a.algorithm: a for a in payload["workflow"]["experiment"].aggregates}
        self.assertEqual(aggregates["timsort"].status, "ok")
        self.assertEqual(aggregates["bubble_sort"].status, "skipped")
        self.assertIn("was not run at n = 10,000", aggregates["bubble_sort"].reason)
        bubble = {p.size: p for p in payload["growth"].points("bubble_sort", "time")}
        self.assertFalse(bubble[1_000].estimated)
        self.assertTrue(bubble[10_000].estimated)

    def test_zoona_methods_cover_every_selected_algorithm(self) -> None:
        keys = ("insertion_sort", "merge_sort", "counting_sort", "radix_sort", "timsort")
        payload = run_analysis(
            self.controller, self._request(DIST_UNIFORM_RANDOM, 200, keys=keys), None, lambda: False
        )
        study = payload["zoona"]
        self.assertEqual(set(study.compare[ZOONA_OWN_LIST]), set(keys))
        self.assertTrue(all(seconds > 0 for seconds in study.compare[ZOONA_OWN_LIST].values()))
        self.assertEqual(len(study.compare), 5)
        for name in ("small_n20", "bounded_k500", "wide_k50000", "sorted_n400"):
            self.assertEqual(set(study.compare[name]), set(keys), name)

        self.assertEqual([entry.algorithm for entry in study.doubling], list(keys))
        for entry in study.doubling:
            self.assertEqual((entry.small, entry.large), (100, 200))
            self.assertGreater(entry.ratio, 0)
        expected = {entry.algorithm: entry.expected for entry in study.doubling}
        self.assertAlmostEqual(expected["insertion_sort"], 4.0)
        self.assertAlmostEqual(expected["counting_sort"], 2.0)

        self.assertEqual(set(study.ranges), set(keys))
        self.assertEqual(study.range_size, 200)
        self.assertEqual(set(study.benchmark), set(keys))
        for row in study.benchmark.values():
            self.assertEqual(row["n"], 200)
            self.assertGreater(row["time_s"], 0)
            self.assertGreater(row["peak_kib"], 0)
        merge = study.ranges["merge_sort"]
        self.assertLess(merge[-1]["peak_kib"], 2 * merge[0]["peak_kib"])
        counting = study.ranges["counting_sort"]
        self.assertEqual([row["k"] for row in counting], [100, 1_000, 10_000, 100_000])
        self.assertGreater(counting[-1]["peak_kib"], 10 * counting[0]["peak_kib"])

        rows = {row["dataset"]: row for row in study.evaluation["rows"]}
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows["small_n20"]["recommended"], "insertion")
        self.assertEqual(rows["bounded_k500"]["recommended"], "counting")
        self.assertEqual(rows["wide_k50000"]["recommended"], "other")
        self.assertIsNone(rows["wide_k50000"]["agrees"])
        self.assertEqual(len(rows[ZOONA_OWN_LIST]["times"]), len(keys))
        self.assertIn("insertion", rows[ZOONA_OWN_LIST]["times"])
        self.assertEqual(study.features[ZOONA_OWN_LIST][0], 200)

    def test_zoona_methods_leave_out_what_was_not_run_and_handle_searching(self) -> None:
        payload = run_analysis(
            self.controller,
            self._request(DIST_UNIFORM_RANDOM, 10_000, keys=("bubble_sort", "timsort"), limit=0.3),
            None,
            lambda: False,
        )
        study = payload["zoona"]
        self.assertEqual(set(study.compare[ZOONA_OWN_LIST]), {"timsort"})
        self.assertEqual([entry.algorithm for entry in study.doubling], ["timsort"])
        self.assertEqual(set(study.compare["sorted_n400"]), {"bubble_sort", "timsort"})
        self.assertTrue(any("Bubble Sort" in note for note in study.notes))

        request = self._request(
            DIST_UNIFORM_RANDOM, 300, keys=("linear_search", "binary_search", "aburas_search")
        )
        request = replace(
            request, task=TASK_SEARCHING, constraints=Constraints(include_sorting_cost=True)
        )
        study = run_analysis(self.controller, request, None, lambda: False)["zoona"]
        self.assertEqual(
            set(study.compare[ZOONA_OWN_LIST]), {"linear_search", "binary_search", "aburas_search"}
        )
        self.assertEqual(study.labels["binary_search"], "Binary Search + sort")
        self.assertEqual(len(study.doubling), 3)
        binary = next(entry for entry in study.doubling if entry.algorithm == "binary_search")
        self.assertTrue(binary.with_sorting)
        self.assertAlmostEqual(binary.expected, expected_ratio(LINEARITHMIC, 150, 300))
        searches = {"linear_search", "binary_search", "aburas_search"}
        self.assertEqual(set(study.ranges), searches)
        self.assertEqual(set(study.benchmark), searches)
        self.assertEqual(set(study.compare["wide_k50000"]), searches)
        rows = study.evaluation["rows"]
        self.assertEqual(len(rows), 5)
        self.assertTrue(all(row["agrees"] is None for row in rows))
        self.assertTrue(all(set(row["times"]) == searches for row in rows))

        sorted_request = replace(
            request,
            dataset=generate_dataset(DIST_ALREADY_SORTED, 300, seed=573),
            distribution=DIST_ALREADY_SORTED,
        )
        study = run_analysis(self.controller, sorted_request, None, lambda: False)["zoona"]
        self.assertEqual(study.labels["binary_search"], "Binary Search")
        self.assertIn("binary_search", study.compare[ZOONA_OWN_LIST])
        self.assertIn("binary_search", study.compare["sorted_n400"])
        self.assertNotIn("binary_search", study.compare["wide_k50000"])
        self.assertNotIn("binary_search", study.ranges)
        self.assertTrue(any("Binary Search" in note for note in study.notes))

    def test_team_suite_result_is_read_as_a_zoona_study(self) -> None:
        study = zoona_study_from_suite(self.controller.run_zoona_suite(repeats=1))
        self.assertEqual(len(study.compare), 4)
        self.assertEqual(
            set(study.compare["bounded_k500"]),
            {"insertion_sort", "counting_sort", "introsort", "timsort"},
        )
        self.assertEqual([entry.algorithm for entry in study.doubling], ["insertion_sort", "counting_sort"])
        self.assertEqual(len(study.ranges["counting_sort"]), 3)

    def test_seed_independent_list_is_counted_once(self) -> None:
        payload = run_analysis(
            self.controller, self._request(DIST_ALREADY_SORTED, 100), None, lambda: False
        )
        self.assertEqual(len(payload["operation_samples"]["merge_sort"]["comparisons"]), 1)

    def test_cancelled_run_skips_the_extra_studies(self) -> None:
        payload = run_analysis(
            self.controller, self._request(DIST_UNIFORM_RANDOM, 100), None, lambda: True
        )
        self.assertEqual(payload["workflow"]["experiment"].status, "incomplete")
        self.assertEqual(payload["growth"].points("merge_sort", "time"), [])
        self.assertIsNone(payload["zoona"])
        self.assertEqual(payload["operation_samples"], {})


if __name__ == "__main__":
    unittest.main()
