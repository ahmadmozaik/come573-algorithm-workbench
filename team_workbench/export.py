from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Sequence

from team_workbench.members.ahmad_mozaik import AburasAnalysis
from team_workbench.models import ExperimentResult
from team_workbench.recommendation import RecommendationResult

RAW_CSV_COLUMNS = [
    "experiment_id",
    "dataset_id",
    "dataset_label",
    "generator_name",
    "size",
    "seed",
    "task",
    "target_mode",
    "algorithm",
    "algorithm_name",
    "owner",
    "variant",
    "repetition",
    "order_position",
    "status",
    "verified",
    "elapsed_ns",
    "peak_memory_bytes",
    "comparisons",
    "data_movements",
    "detail",
]

AGGREGATE_CSV_COLUMNS = [
    "experiment_id",
    "dataset_id",
    "dataset_label",
    "generator_name",
    "size",
    "task",
    "target_mode",
    "algorithm",
    "algorithm_name",
    "owner",
    "variant",
    "status",
    "valid_runs",
    "failed_runs",
    "median_time_ns",
    "q1_time_ns",
    "q3_time_ns",
    "iqr_time_ns",
    "median_memory_bytes",
    "q1_memory_bytes",
    "q3_memory_bytes",
    "iqr_memory_bytes",
    "median_comparisons",
    "comparisons_per_element",
    "median_data_movements",
    "movement_definition",
    "reason",
]


def export_experiment(
    result: ExperimentResult,
    output_dir: str | Path = "benchmark-output",
    *,
    recommendations: Sequence[RecommendationResult] = (),
) -> dict[str, Path]:
    """FR-07 & AT-08: Export raw repetitions (CSV), aggregates (CSV), and full record (JSON)."""
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    stem = f"{result.task}_{result.experiment_id}"
    raw_csv_path = out_path / f"{stem}_raw.csv"
    agg_csv_path = out_path / f"{stem}_aggregates.csv"
    json_path = out_path / f"{stem}.json"

    with raw_csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=RAW_CSV_COLUMNS)
        writer.writeheader()
        for row in result.raw_runs:
            writer.writerow(row.as_dict())

    with agg_csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=AGGREGATE_CSV_COLUMNS)
        writer.writeheader()
        for agg in result.aggregates:
            writer.writerow(agg.as_dict())

    payload: dict[str, Any] = result.as_dict()
    payload["units"] = {
        "elapsed_ns": "nanoseconds",
        "peak_memory_bytes": "bytes",
        "comparisons": "count",
        "data_movements": "count",
    }
    if recommendations:
        payload["recommendations"] = [r.as_dict() for r in recommendations]

    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    return {
        "raw_csv": raw_csv_path,
        "aggregates_csv": agg_csv_path,
        "json": json_path,
    }


def export_aburas_sweep(
    analyses: Sequence[AburasAnalysis],
    output_path: str | Path,
) -> Path:
    """Export Section 3.12 Aburas Search sweep to CSV."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [a.as_dict() for a in analyses]
    if not rows:
        path.write_text("", encoding="utf-8")
        return path
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path
