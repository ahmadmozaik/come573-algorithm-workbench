from __future__ import annotations

import csv
import json
import os
from pathlib import Path
import random
import tempfile
import unittest

from team_workbench.controller import WorkbenchController
from team_workbench.datasets import (
    DIST_ALREADY_SORTED,
    DIST_BOUNDED_RANGE,
    DIST_DUPLICATE_HEAVY,
    DIST_NEARLY_SORTED,
    DIST_REVERSE_SORTED,
    DIST_UNIFORM_RANDOM,
    build_dataset,
    generate_dataset,
    import_dataset_from_file,
)
from team_workbench.export import export_experiment
from team_workbench.instrumentation import verify_algorithm_stability
from team_workbench.members.ahmad_mozaik import (
    OUTCOME_AMBIGUOUS,
    OUTCOME_UNIQUE,
    STANDARD_CONVENTION,
    AburasConvention,
)
from team_workbench.models import (
    RUN_INELIGIBLE,
    RUN_OK,
    STATUS_INCOMPLETE,
    TASK_SEARCHING,
    TASK_SORTING,
    VARIANT_WITH_SORTING_COST,
    Constraints,
    ExperimentConfig,
)
from team_workbench.visualization import generate_separate_charts


class AcceptanceTestsTable34(unittest.TestCase):
    """Minimum acceptance tests AT-01 through AT-11 from Phase I Report Table 3.4."""

    def setUp(self) -> None:
        self.controller = WorkbenchController()

    def test_at01_boundary_cases(self) -> None:
        """AT-01: Empty, one-element, sorted, reverse, duplicate, and negative-value cases."""
        cases = [
            [],
            [7],
            [1, 2, 3, 4, 5],
            [5, 4, 3, 2, 1],
            [3, 1, 3, 2, 1, 3],
            [-10, 0, -5, 12, -10, 4],
        ]
        for spec in self.controller.registry.for_task(TASK_SORTING):
            for case in cases:
                with self.subTest(algo=spec.key, case=case):
                    original = list(case)
                    self.assertEqual(spec.callable_fn(original), sorted(case))
                    self.assertEqual(original, case)

        for spec in self.controller.registry.for_task(TASK_SEARCHING):
            self.assertEqual(spec.callable_fn([], 5), -1)
            self.assertEqual(spec.callable_fn([7], 7), 0)
            self.assertEqual(spec.callable_fn([7], 9), -1)
            sorted_neg = [-10, -5, -5, 0, 4, 12]
            idx = spec.callable_fn(sorted_neg, -5)
            self.assertIn(idx, (1, 2))
            self.assertEqual(spec.callable_fn(sorted_neg, 99), -1)

    def test_at02_random_property_tests_against_oracle(self) -> None:
        """AT-02: Random property tests against Python reference; original input preserved."""
        rng = random.Random(2026)
        for trial in range(5):
            data = [rng.randint(-500, 500) for _ in range(75)]
            expected = sorted(data)
            for spec in self.controller.registry.for_task(TASK_SORTING):
                copy_before = list(data)
                actual = spec.callable_fn(copy_before)
                self.assertEqual(actual, expected, msg=f"{spec.key} failed trial {trial}")
                self.assertEqual(copy_before, data)

    def test_at03_stability_on_keyed_records(self) -> None:
        """AT-03: Declared-stable comparison/hybrid implementations preserve original tie order."""
        for spec in self.controller.registry.for_task(TASK_SORTING):
            check = verify_algorithm_stability(spec)
            if check.checked and spec.stable is True:
                self.assertTrue(check.empirically_stable, msg=f"{spec.key} broke stability: {check.note}")
            if spec.key == "timsort":
                self.assertTrue(check.empirically_stable)
            if spec.key in ("selection_sort", "cycle_sort", "heap_sort", "introsort"):
                self.assertFalse(check.empirically_stable)

    def test_at04_binary_search_on_unsorted_input(self) -> None:
        """AT-04: Binary Search on unsorted input rejected or sorting cost made explicit."""
        unsorted_ds = generate_dataset(DIST_UNIFORM_RANDOM, 120, seed=7)
        cfg = ExperimentConfig(warmup_runs=1, repetitions=2, measure_memory=False)

        # Default: rejected as ineligible
        res_reject = self.controller.engine.run_experiment(
            task=TASK_SEARCHING,
            datasets=[unsorted_ds],
            algorithm_keys=["binary_search"],
            search_target_modes=("present",),
            config=cfg,
            constraints=Constraints(include_sorting_cost=False),
        )
        self.assertEqual(len(res_reject.aggregates), 1)
        self.assertEqual(res_reject.aggregates[0].status, RUN_INELIGIBLE)
        self.assertIn("sorted", res_reject.aggregates[0].reason.lower())

        # Explicit sorting cost included
        res_include = self.controller.engine.run_experiment(
            task=TASK_SEARCHING,
            datasets=[unsorted_ds],
            algorithm_keys=["binary_search"],
            search_target_modes=("present",),
            config=cfg,
            constraints=Constraints(include_sorting_cost=True),
        )
        self.assertEqual(res_include.aggregates[0].status, RUN_OK)
        self.assertEqual(res_include.aggregates[0].variant, VARIANT_WITH_SORTING_COST)

    def test_at05_counting_sort_excessive_range_or_incompatible_data(self) -> None:
        """AT-05: Counting Sort with excessive range or float/string data clearly marked ineligible."""
        wide_ds = build_dataset([0, 500_000, 10, 250_000], generator_name="wide_range", seed=1)
        float_ds = build_dataset([1.5, 2.3, 0.4, 9.1], generator_name="floats", seed=2)
        cfg = ExperimentConfig(warmup_runs=0, repetitions=1, measure_memory=False)

        res = self.controller.engine.run_experiment(
            task=TASK_SORTING,
            datasets=[wide_ds, float_ds],
            algorithm_keys=["counting_sort"],
            config=cfg,
            constraints=Constraints(max_key_range=10_000),
        )
        self.assertEqual(len(res.aggregates), 2)
        for agg in res.aggregates:
            self.assertEqual(agg.status, RUN_INELIGIBLE)
            self.assertTrue(len(agg.reason) > 0)

    def test_at06_deterministic_generator_and_profile_hash(self) -> None:
        """AT-06: Same generator seed and parameters yield identical dataset and SHA-256 hash."""
        for dist in (
            DIST_UNIFORM_RANDOM,
            DIST_ALREADY_SORTED,
            DIST_REVERSE_SORTED,
            DIST_NEARLY_SORTED,
            DIST_DUPLICATE_HEAVY,
            DIST_BOUNDED_RANGE,
        ):
            ds1 = generate_dataset(dist, 200, seed=1234)
            ds2 = generate_dataset(dist, 200, seed=1234)
            self.assertEqual(ds1.values, ds2.values)
            self.assertEqual(ds1.profile.content_hash, ds2.profile.content_hash)
            self.assertEqual(ds1.dataset_id, ds2.dataset_id)

    def test_at07_benchmark_excludes_warmup_and_retains_ten_raw_rows(self) -> None:
        """AT-07: Warm-up excluded; exactly 10 raw measured rows retained per valid pair."""
        ds = generate_dataset(DIST_BOUNDED_RANGE, 80, seed=573)
        cfg = ExperimentConfig(warmup_runs=1, repetitions=10, measure_memory=False)
        res = self.controller.engine.run_experiment(
            task=TASK_SORTING,
            datasets=[ds],
            algorithm_keys=["introsort", "timsort", "counting_sort"],
            config=cfg,
        )
        self.assertEqual(len(res.raw_runs), 30)
        for algo in ("introsort", "timsort", "counting_sort"):
            algo_rows = [r for r in res.raw_runs if r.algorithm == algo]
            self.assertEqual(len(algo_rows), 10)
            self.assertEqual([r.repetition for r in algo_rows], list(range(1, 11)))
        for agg in res.aggregates:
            self.assertEqual(agg.valid_runs, 10)
            self.assertIsNotNone(agg.median_time_ns)
            self.assertIsNotNone(agg.iqr_time_ns)

    def test_at08_csv_json_export_and_import_agreement(self) -> None:
        """AT-08: CSV/JSON export values, units, metadata, and aggregates agree with results."""
        ds = generate_dataset(DIST_NEARLY_SORTED, 60, seed=99)
        cfg = ExperimentConfig(warmup_runs=1, repetitions=3)
        out = self.controller.run_workflow(
            task=TASK_SORTING,
            datasets=[ds],
            algorithm_keys=["insertion_sort", "merge_sort", "timsort"],
            config=cfg,
            output_dir=None,
        )
        result = out["experiment"]
        recs = out["recommendations"]

        with tempfile.TemporaryDirectory() as tmp:
            paths = export_experiment(result, Path(tmp), recommendations=recs)
            charts = generate_separate_charts(result, Path(tmp), zoona=self.controller.zoona)
            self.assertTrue(paths["raw_csv"].is_file())
            self.assertTrue(paths["aggregates_csv"].is_file())
            self.assertTrue(paths["json"].is_file())
            self.assertTrue(charts["runtime_svg"].is_file())
            self.assertTrue(charts["comparisons_svg"].is_file())

            with paths["raw_csv"].open("r", encoding="utf-8") as fh:
                raw_csv_rows = list(csv.DictReader(fh))
            self.assertEqual(len(raw_csv_rows), len(result.raw_runs))

            with paths["aggregates_csv"].open("r", encoding="utf-8") as fh:
                agg_csv_rows = list(csv.DictReader(fh))
            self.assertEqual(len(agg_csv_rows), len(result.aggregates))

            payload = json.loads(paths["json"].read_text(encoding="utf-8"))
            self.assertEqual(payload["experiment_id"], result.experiment_id)
            self.assertEqual(payload["units"]["elapsed_ns"], "nanoseconds")
            self.assertEqual(payload["units"]["peak_memory_bytes"], "bytes")
            self.assertEqual(len(payload["raw_runs"]), len(result.raw_runs))
            self.assertEqual(len(payload["aggregates"]), len(result.aggregates))
            self.assertEqual(len(payload["recommendations"]), 1)

            # Also verify CSV dataset import (FR-01)
            sample_csv = Path(tmp) / "custom.csv"
            sample_csv.write_text("value\n10\n3\n7\n3\n", encoding="utf-8")
            imported = import_dataset_from_file(sample_csv)
            self.assertEqual(imported.values, (10, 3, 7, 3))

    def test_at09_cancellation_and_gui_smoke(self) -> None:
        """AT-09: Cancellation labels partial runs incomplete; PySide6 GUI initializes cleanly."""
        ds = generate_dataset(DIST_UNIFORM_RANDOM, 80, seed=573)
        calls = 0

        def cancel_after_two() -> bool:
            nonlocal calls
            calls += 1
            return calls > 5

        res = self.controller.engine.run_experiment(
            task=TASK_SORTING,
            datasets=[ds],
            algorithm_keys=["selection_sort", "bubble_sort", "merge_sort", "timsort"],
            config=ExperimentConfig(warmup_runs=0, repetitions=5, measure_memory=False, measure_operations=False),
            should_cancel=cancel_after_two,
        )
        self.assertEqual(res.status, STATUS_INCOMPLETE)
        self.assertIn("incomplete", res.status_detail.lower())

        # Offscreen PySide6 2-page GUI end-to-end smoke check
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6 import QtWidgets
        from team_workbench.gui import MainWindow

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        win = MainWindow(controller=self.controller)
        self.assertEqual(win.pages.count(), 2)
        self.assertEqual(win.pages.currentIndex(), 0)

        # Configure Page 1 (size + distribution) and populate Page 2 results dashboard
        win.size_spin.setValue(60)
        win.dist_combo.setCurrentIndex(0)
        ds_gui = win._build_current_dataset()
        wf = self.controller.run_workflow(
            task=TASK_SORTING,
            datasets=[ds_gui],
            algorithm_keys=["insertion_sort", "merge_sort", "counting_sort", "introsort", "timsort"],
            config=ExperimentConfig(warmup_runs=1, repetitions=2),
        )
        z_suite = self.controller.run_zoona_suite(repeats=2)
        win._on_finished({"dataset": ds_gui, "workflow": wf, "zoona_suite": z_suite})

        self.assertEqual(win.pages.currentIndex(), 1)
        self.assertEqual(win.bigo_table.rowCount(), 5)
        self.assertGreater(len(win.chart_elapsed._items), 0)
        self.assertGreater(len(win.chart_comparisons._items), 0)
        self.assertGreater(len(win.chart_movements._items), 0)
        self.assertGreater(len(win.chart_memory._items), 0)
        self.assertEqual(len(win.chart_quality._items), 5)
        self.assertIn("Zoona.doubling_check()", win.zoona_summary_box.toPlainText())

        win.show()
        app.processEvents()
        win.close()
        app.processEvents()

    def test_at10_recommendation_on_held_out_profiles(self) -> None:
        """AT-10: No constraint violation; score and explanation reproducible on held-out profiles."""
        summary = self.controller.run_held_out_evaluation(
            task=TASK_SORTING,
            calibration_sizes=(60, 120),
            held_out_sizes=(90,),
            constraints=Constraints(require_stable=True),
            config=ExperimentConfig(warmup_runs=1, repetitions=2, measure_memory=False, measure_operations=False),
        )
        self.assertEqual(summary.constraint_violations, 0)
        self.assertEqual(summary.total_profiles, 6)
        self.assertGreaterEqual(summary.mean_explanation_completeness, 0.9)
        for row in summary.rows:
            chosen_spec = self.controller.registry.get(row["recommended"])
            self.assertTrue(chosen_spec.stable)

    def test_at11_aburas_search_convergence_and_state_transition(self) -> None:
        """AT-11: Every initial position for N=21 reaches pos 10 in 3 rounds; general N handled."""
        am = self.controller.ahmad_mozaik
        v21 = am.exhaustive_verify(21, STANDARD_CONVENTION)
        self.assertEqual(v21["rounds"], 3)
        self.assertEqual(v21["outcome"], OUTCOME_UNIQUE)
        self.assertEqual(v21["terminal_positions"], [10])
        self.assertTrue(v21["all_match_formal_transition"])

        # Even m = 6 -> N = 18 produces two adjacent fixed positions (ambiguous terminal set!)
        v18 = am.exhaustive_verify(18, STANDARD_CONVENTION)
        self.assertEqual(v18["outcome"], OUTCOME_AMBIGUOUS)
        self.assertEqual(len(v18["terminal_positions"]), 2)
        self.assertTrue(v18["all_match_formal_transition"])

        # Non-divisible by 3 (N = 20, N = 22) agrees with piecewise formal transition
        for n_val in (20, 22):
            vn = am.exhaustive_verify(n_val, STANDARD_CONVENTION)
            self.assertTrue(vn["all_match_formal_transition"])

        # Alternative convention (top placement, reversed piles)
        alt_conv = AburasConvention(selected_placement="top", pile_orientation="reversed")
        v_alt = am.exhaustive_verify(21, alt_conv)
        self.assertTrue(v_alt["all_match_formal_transition"])


if __name__ == "__main__":
    unittest.main()
