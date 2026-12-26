from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from team_workbench.benchmark import BenchmarkEngine, CancelCheck, ProgressCallback
from team_workbench.datasets import (
    DIST_ALREADY_SORTED,
    DIST_BOUNDED_RANGE,
    DIST_DUPLICATE_HEAVY,
    DIST_NEARLY_SORTED,
    DIST_REVERSE_SORTED,
    DIST_UNIFORM_RANDOM,
    PRIMARY_SORTING_DISTRIBUTIONS,
    generate_dataset,
    import_dataset_from_file,
)
from team_workbench.export import export_aburas_sweep, export_experiment
from team_workbench.members.ahmad_mozaik import STANDARD_CONVENTION, AburasConvention
from team_workbench.models import (
    TASK_SEARCHING,
    TASK_SORTING,
    Constraints,
    Dataset,
    ExperimentConfig,
    ExperimentResult,
)
from team_workbench.recommendation import (
    HeldOutEvaluationSummary,
    RecommendationEngine,
    RecommendationResult,
    ScoreWeights,
)
from team_workbench.registry import AlgorithmRegistry
from team_workbench.visualization import generate_separate_charts


class WorkbenchController:
    """Section 3.2 (Figure 3.1) & 3.7 (Figure 3.2) Controller orchestrating all layers."""

    def __init__(self) -> None:
        self.registry = AlgorithmRegistry()
        self.engine = BenchmarkEngine(self.registry)
        self.recommender = RecommendationEngine(self.registry)

        # Direct access to all 7 team member class instances
        self.mahmoud = self.registry.mahmoud
        self.nisa = self.registry.nisa
        self.husna = self.registry.husna
        self.kerem = self.registry.kerem
        self.mustafa = self.registry.mustafa
        self.ahmad_mozaik = self.registry.ahmad_mozaik
        self.zoona = self.registry.zoona

    def build_datasets(
        self,
        distributions: Sequence[str] = PRIMARY_SORTING_DISTRIBUTIONS,
        sizes: Sequence[int] = (100, 1_000),
        *,
        seed: int = 573,
    ) -> list[Dataset]:
        datasets: list[Dataset] = []
        for size in sizes:
            for idx, dist in enumerate(distributions):
                datasets.append(generate_dataset(dist, size, seed=seed + idx))
        return datasets

    def import_dataset(self, file_path: str | Path, *, label: str | None = None) -> Dataset:
        return import_dataset_from_file(file_path, label=label)

    def run_workflow(
        self,
        *,
        task: str = TASK_SORTING,
        datasets: Sequence[Dataset],
        algorithm_keys: Sequence[str] | None = None,
        search_target_modes: Sequence[str] = ("first", "middle", "last", "absent"),
        config: ExperimentConfig | None = None,
        constraints: Constraints | None = None,
        weights: ScoreWeights | None = None,
        output_dir: str | Path | None = None,
        create_charts: bool = True,
        on_progress: ProgressCallback | None = None,
        should_cancel: CancelCheck | None = None,
    ) -> dict[str, Any]:
        """Execute Figure 3.2 steps 1-8: Profile -> Validate -> Warm-up -> Measure -> Verify -> Aggregate -> Recommend -> Export."""
        cons = constraints or Constraints()
        result = self.engine.run_experiment(
            task=task,
            datasets=datasets,
            algorithm_keys=algorithm_keys,
            search_target_modes=search_target_modes,
            config=config,
            constraints=cons,
            on_progress=on_progress,
            should_cancel=should_cancel,
        )

        recommendations: list[RecommendationResult] = []
        for ds in datasets:
            rec = self.recommender.recommend(
                task=task,
                features=ds.features,
                constraints=cons,
                evidence=(result,),
                weights=weights,
                dataset_id=ds.dataset_id,
            )
            recommendations.append(rec)

        exports: dict[str, Path] = {}
        charts: dict[str, Path] = {}
        if output_dir is not None:
            exports = export_experiment(result, output_dir, recommendations=recommendations)
            if create_charts:
                charts = generate_separate_charts(result, output_dir, zoona=self.zoona)

        return {
            "experiment": result,
            "recommendations": recommendations,
            "exports": exports,
            "charts": charts,
        }

    def run_zoona_suite(self, *, seed: int = 573, repeats: int = 5) -> dict[str, Any]:
        """Run Zoona's exact benchmarking, doubling-check, range-sensitivity, and recommender_eval
        using Mahmoud's insertion_sort and Husna's counting_sort (and Kerem's timsort/introsort)."""
        ds_small = generate_dataset(DIST_UNIFORM_RANDOM, 20, seed=seed, low=0, high=500).fresh_copy()
        ds_bounded = generate_dataset(DIST_BOUNDED_RANGE, 400, seed=seed + 1, bounded_max=500).fresh_copy()
        ds_wide = generate_dataset(DIST_UNIFORM_RANDOM, 400, seed=seed + 2, low=0, high=50_000).fresh_copy()
        ds_sorted = generate_dataset(DIST_ALREADY_SORTED, 400, seed=seed + 3).fresh_copy()

        datasets = {
            "small_n20": ds_small,
            "bounded_k500": ds_bounded,
            "wide_k50000": ds_wide,
            "sorted_n400": ds_sorted,
        }

        doubling_insertion = self.zoona.doubling_check(
            self.mahmoud.insertion_sort,
            generate_dataset(DIST_REVERSE_SORTED, 150, seed=seed).fresh_copy(),
            generate_dataset(DIST_REVERSE_SORTED, 300, seed=seed).fresh_copy(),
            expected=4.0,
            repeats=repeats,
        )
        doubling_counting = self.zoona.doubling_check(
            self.husna.counting_sort,
            generate_dataset(DIST_BOUNDED_RANGE, 500, seed=seed, bounded_max=500).fresh_copy(),
            generate_dataset(DIST_BOUNDED_RANGE, 1000, seed=seed, bounded_max=500).fresh_copy(),
            expected=2.0,
            repeats=repeats,
        )
        range_sens = self.zoona.range_sensitivity(
            self.husna.counting_sort,
            {
                100: generate_dataset(DIST_BOUNDED_RANGE, 400, seed=seed, bounded_max=99).fresh_copy(),
                1_000: generate_dataset(DIST_BOUNDED_RANGE, 400, seed=seed, bounded_max=999).fresh_copy(),
                10_000: generate_dataset(DIST_BOUNDED_RANGE, 400, seed=seed, bounded_max=9_999).fresh_copy(),
            },
            repeats=repeats,
        )
        compare = self.zoona.compare_times(
            datasets,
            algorithms={
                "insertion (Mahmoud)": self.mahmoud.insertion_sort,
                "counting (Husna)": self.husna.counting_sort,
                "introsort (Kerem)": self.kerem.introsort,
                "timsort (Kerem)": self.kerem.timsort,
            },
            repeats=repeats,
        )
        rec_eval = self.zoona.recommender_eval(datasets, repeats=repeats)

        return {
            "doubling_insertion_mahmoud": doubling_insertion,
            "doubling_counting_husna": doubling_counting,
            "range_sensitivity_husna": range_sens,
            "compare_times": compare,
            "recommender_eval": rec_eval,
        }

    def run_held_out_evaluation(
        self,
        *,
        task: str = TASK_SORTING,
        calibration_sizes: Sequence[int] = (100, 500),
        held_out_sizes: Sequence[int] = (200, 600),
        constraints: Constraints | None = None,
        config: ExperimentConfig | None = None,
        tolerance: float = 0.25,
    ) -> HeldOutEvaluationSummary:
        dists = (
            (DIST_UNIFORM_RANDOM, DIST_ALREADY_SORTED, DIST_REVERSE_SORTED, DIST_NEARLY_SORTED, DIST_DUPLICATE_HEAVY, DIST_BOUNDED_RANGE)
            if task == TASK_SORTING
            else (DIST_ALREADY_SORTED, DIST_UNIFORM_RANDOM)
        )
        cal_ds = self.build_datasets(dists, calibration_sizes, seed=101)
        ho_ds = self.build_datasets(dists, held_out_sizes, seed=909)
        return self.recommender.evaluate_held_out(
            task=task,
            calibration_datasets=cal_ds,
            held_out_datasets=ho_ds,
            constraints=constraints,
            config=config,
            tolerance=tolerance,
        )

    def run_aburas_study(
        self,
        *,
        sizes: Sequence[int] = (21, 15, 18, 20, 22, 27),
        all_conventions: bool = False,
        output_csv: str | Path | None = None,
    ) -> dict[str, Any]:
        conventions = (
            self.ahmad_mozaik.all_conventions() if all_conventions else (STANDARD_CONVENTION,)
        )
        n21_verify = self.ahmad_mozaik.exhaustive_verify(21, STANDARD_CONVENTION)
        analyses = self.ahmad_mozaik.sweep_aburas(sizes, conventions)
        csv_path = export_aburas_sweep(analyses, output_csv) if output_csv is not None else None
        return {
            "n21_exhaustive": n21_verify,
            "analyses": analyses,
            "csv_path": csv_path,
        }
