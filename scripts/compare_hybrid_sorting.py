from __future__ import annotations

import argparse
from pathlib import Path

from algorithm_workbench.algorithms.sorting import (
    export_comparison_results,
    run_reference_benchmark_suite,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run IntroSort, TimSort, and Python Reference comparisons and export results."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("benchmark-output"),
        help="Directory where CSV, JSON, and Markdown result files will be saved.",
    )
    parser.add_argument(
        "--sizes",
        type=int,
        nargs="+",
        default=[100, 1000, 5000],
        help="Dataset sizes to benchmark.",
    )
    args = parser.parse_args()

    rows = run_reference_benchmark_suite(sizes=args.sizes)
    saved_files = export_comparison_results(rows, output_dir=args.output_dir)

    print(
        f"{'Pattern':<16} {'Size':>6} {'Algorithm':<18} "
        f"{'Comparisons':>12} {'Swaps':>10} {'Writes':>10} {'Time (ms)':>10}"
    )
    print("-" * 88)
    for row in rows:
        print(
            f"{row.pattern:<16} {row.size:>6} {row.algorithm:<18} "
            f"{row.comparisons:>12} {row.swaps:>10} {row.writes:>10} {row.elapsed_ms:>10.4f}"
        )

    print("\nSaved files:")
    for fmt, file_path in saved_files.items():
        print(f"  - {fmt}: {file_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
