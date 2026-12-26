from __future__ import annotations

import argparse
from pathlib import Path
import sys

from team_workbench.controller import WorkbenchController
from team_workbench.datasets import (
    DIST_ALREADY_SORTED,
    DIST_BOUNDED_RANGE,
    DIST_NEARLY_SORTED,
    DIST_UNIFORM_RANDOM,
    PRIMARY_SORTING_DISTRIBUTIONS,
)
from team_workbench.models import (
    MEMORY_BALANCED,
    MEMORY_LOW,
    TASK_SEARCHING,
    TASK_SORTING,
    Constraints,
    ExperimentConfig,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="team-workbench",
        description="COME573 Group 1 Interactive Algorithm Workbench (7 member classes + Phase I methodology).",
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("gui", help="Launch the PySide6 desktop GUI.")
    sub.add_parser("list", help="List all 7 member classes and registered algorithms.")

    bench = sub.add_parser("benchmark", help="Run controlled benchmark protocol (Sections 3.4-3.9).")
    bench.add_argument("--task", choices=(TASK_SORTING, TASK_SEARCHING), default=TASK_SORTING)
    bench.add_argument("--sizes", type=int, nargs="+", default=[100, 1000])
    bench.add_argument(
        "--distributions",
        nargs="+",
        default=list(PRIMARY_SORTING_DISTRIBUTIONS),
    )
    bench.add_argument("--algorithms", nargs="+", default=None)
    bench.add_argument("--seed", type=int, default=573)
    bench.add_argument("--warmup", type=int, default=1)
    bench.add_argument("--repetitions", type=int, default=10)
    bench.add_argument("--require-stable", action="store_true")
    bench.add_argument("--include-sorting-cost", action="store_true")
    bench.add_argument("--memory-preference", choices=(MEMORY_BALANCED, MEMORY_LOW), default=MEMORY_BALANCED)
    bench.add_argument("--output-dir", type=Path, default=Path("benchmark-output"))

    sub.add_parser("zoona", help="Run Zoona's benchmarking, comparison, and recommender suite.")

    ev = sub.add_parser("evaluate", help="Run Section 3.6 calibration vs held-out evaluation.")
    ev.add_argument("--task", choices=(TASK_SORTING, TASK_SEARCHING), default=TASK_SORTING)
    ev.add_argument("--calibration-sizes", type=int, nargs="+", default=[100, 500])
    ev.add_argument("--held-out-sizes", type=int, nargs="+", default=[200, 600])

    ab = sub.add_parser("aburas", help="Run Section 3.3.1 & 3.12 Aburas Search study.")
    ab.add_argument("--sizes", type=int, nargs="+", default=[21, 15, 18, 20, 22, 27])
    ab.add_argument("--all-conventions", action="store_true")
    ab.add_argument("--output", type=Path, default=None)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    controller = WorkbenchController()

    if args.command in (None, "gui"):
        from team_workbench.gui import launch_gui

        return launch_gui(controller)

    if args.command == "list":
        print("=== Team Member Classes ===")
        for info in controller.registry.members_summary():
            print(f"  class {info['class']:<12} ({info['member']}): {', '.join(info['methods'])}")
        print("\n=== Registered Algorithms (Table 3.1) ===")
        for spec in controller.registry.all_specs():
            print(
                f"  {spec.key:<22} | {spec.owner_class:<12} | {spec.family:<14} | "
                f"{spec.best_time} / {spec.average_time} / {spec.worst_time} | space={spec.auxiliary_space}"
            )
        return 0

    if args.command == "benchmark":
        dists = (
            args.distributions
            if args.task == TASK_SORTING
            else [DIST_ALREADY_SORTED, DIST_UNIFORM_RANDOM]
        )
        datasets = controller.build_datasets(dists, args.sizes, seed=args.seed)
        cfg = ExperimentConfig(
            warmup_runs=args.warmup,
            repetitions=args.repetitions,
            order_seed=args.seed,
        )
        cons = Constraints(
            require_stable=args.require_stable,
            memory_preference=args.memory_preference,
            include_sorting_cost=args.include_sorting_cost,
        )
        out = controller.run_workflow(
            task=args.task,
            datasets=datasets,
            algorithm_keys=args.algorithms,
            config=cfg,
            constraints=cons,
            output_dir=args.output_dir,
        )
        exp = out["experiment"]
        print(f"Experiment {exp.experiment_id} ({exp.status}) — {len(exp.raw_runs)} raw runs")
        for agg in exp.aggregates:
            med_ms = "N/A" if agg.median_time_ns is None else f"{agg.median_time_ns / 1e6:.4f} ms"
            print(
                f"  {agg.dataset_label:<32} | {agg.algorithm_name:<18} | {agg.status:<10} | "
                f"median={med_ms:<12} | comps={agg.median_comparisons}"
            )
        print("\nRecommendations:")
        for rec in out["recommendations"]:
            print(f"  - {rec.explanation}")
        print("\nExported files:")
        for k, v in {**out["exports"], **out["charts"]}.items():
            print(f"  - {k}: {v}")
        return 0

    if args.command == "zoona":
        res = controller.run_zoona_suite()
        print("Doubling check (Mahmoud insertion_sort):", res["doubling_insertion_mahmoud"])
        print("Doubling check (Husna counting_sort):   ", res["doubling_counting_husna"])
        print("Range sensitivity (Husna counting_sort):", res["range_sensitivity_husna"])
        print("Recommender eval accuracy:              ", res["recommender_eval"]["accuracy"])
        return 0

    if args.command == "evaluate":
        summary = controller.run_held_out_evaluation(
            task=args.task,
            calibration_sizes=args.calibration_sizes,
            held_out_sizes=args.held_out_sizes,
        )
        print(
            f"Held-out evaluation ({summary.total_profiles} profiles): "
            f"top1={summary.top1_hit_rate:.2%}, within_tol={summary.within_tolerance_rate:.2%}, "
            f"mean_regret={summary.mean_regret:.4f}, violations={summary.constraint_violations}"
        )
        return 0

    if args.command == "aburas":
        study = controller.run_aburas_study(
            sizes=args.sizes,
            all_conventions=args.all_conventions,
            output_csv=args.output,
        )
        v21 = study["n21_exhaustive"]
        print(
            f"N=21 exhaustive: rounds={v21['rounds']}, outcome={v21['outcome']}, "
            f"terminal={v21['terminal_positions']}, matches_recurrence={v21['all_match_formal_transition']}"
        )
        for a in study["analyses"][:20]:
            print(
                f"  n={a.n:<3} (mod3={a.n % 3}) | {a.convention.selected_placement:<6} | "
                f"rounds={a.rounds} | {a.outcome:<9} | terminal={list(a.terminal_positions)}"
            )
        if study["csv_path"]:
            print(f"Exported sweep CSV: {study['csv_path']}")
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
