from __future__ import annotations

from collections.abc import Sequence
import csv
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import random
import time
from typing import Any, Generic, TypeVar

from algorithm_workbench.algorithms.models import AlgorithmMetadata, OperationMetrics, RunResult
from algorithm_workbench.algorithms.sorting.introsort import introsort
from algorithm_workbench.algorithms.sorting.timsort import timsort

T = TypeVar("T")

PYTHON_REFERENCE_METADATA = AlgorithmMetadata(
    name="Python Reference Sort (CPython Timsort/Powersort)",
    category="reference_sorting",
    best_time="O(n)",
    average_time="O(n log n)",
    worst_time="O(n log n)",
    auxiliary_space="O(n)",
    stable=True,
    in_place=False,
    requires_sorted_input=False,
    notes="Python's built-in sorted() instrumented with a comparison-counting wrapper.",
)


class _TrackedElement:
    __slots__ = ("value", "metrics")

    def __init__(self, value: Any, metrics: OperationMetrics) -> None:
        self.value = value
        self.metrics = metrics

    def __lt__(self, other: _TrackedElement) -> bool:
        self.metrics.comparisons += 1
        return bool(self.value < other.value)

    def __le__(self, other: _TrackedElement) -> bool:
        self.metrics.comparisons += 1
        return bool(self.value <= other.value)

    def __gt__(self, other: _TrackedElement) -> bool:
        self.metrics.comparisons += 1
        return bool(self.value > other.value)

    def __ge__(self, other: _TrackedElement) -> bool:
        self.metrics.comparisons += 1
        return bool(self.value >= other.value)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _TrackedElement):
            return NotImplemented
        self.metrics.comparisons += 1
        return bool(self.value == other.value)


@dataclass(frozen=True, slots=True)
class ReferenceComparisonReport(Generic[T]):
    input_size: int
    introsort_matches_reference: bool
    timsort_matches_reference: bool
    timsort_preserves_reference_stability: bool
    introsort_result: RunResult[list[T]]
    timsort_result: RunResult[list[T]]
    reference_result: RunResult[list[T]]


@dataclass(frozen=True, slots=True)
class BenchmarkRow:
    pattern: str
    size: int
    algorithm: str
    comparisons: int
    swaps: int
    writes: int
    recursive_calls: int
    elapsed_ms: float
    matches_reference: bool
    stable_match: bool
    extra: dict[str, int | float | str]


def python_reference_sort(data: Sequence[T]) -> RunResult[list[T]]:
    if isinstance(data, (str, bytes, bytearray)) or not isinstance(data, Sequence):
        raise TypeError("Input data must be a sequence of comparable elements (not str or bytes).")

    metrics = OperationMetrics()
    wrapped = [_TrackedElement(item, metrics) for item in data]

    start_time = time.perf_counter()
    sorted_wrapped = sorted(wrapped)
    elapsed = time.perf_counter() - start_time

    output: list[T] = [item.value for item in sorted_wrapped]
    return RunResult(
        output=output,
        metrics=metrics,
        elapsed_seconds=elapsed,
        metadata={
            "name": PYTHON_REFERENCE_METADATA.name,
            "category": PYTHON_REFERENCE_METADATA.category,
            "best_time": PYTHON_REFERENCE_METADATA.best_time,
            "average_time": PYTHON_REFERENCE_METADATA.average_time,
            "worst_time": PYTHON_REFERENCE_METADATA.worst_time,
            "auxiliary_space": PYTHON_REFERENCE_METADATA.auxiliary_space,
            "stable": PYTHON_REFERENCE_METADATA.stable,
            "in_place": PYTHON_REFERENCE_METADATA.in_place,
        },
    )


@dataclass(frozen=True, slots=True)
class _KeyOnlyItem:
    key: Any
    original_index: int

    def __lt__(self, other: _KeyOnlyItem) -> bool:
        return bool(self.key < other.key)

    def __le__(self, other: _KeyOnlyItem) -> bool:
        return bool(self.key <= other.key)

    def __gt__(self, other: _KeyOnlyItem) -> bool:
        return bool(self.key > other.key)

    def __ge__(self, other: _KeyOnlyItem) -> bool:
        return bool(self.key >= other.key)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _KeyOnlyItem):
            return NotImplemented
        return bool(self.key == other.key)


def compare_with_python_reference(data: Sequence[T]) -> ReferenceComparisonReport[T]:
    introsort_res = introsort(data)
    timsort_res = timsort(data)
    reference_res = python_reference_sort(data)

    tagged = [_KeyOnlyItem(key=val, original_index=idx) for idx, val in enumerate(data)]
    timsort_tagged = timsort(tagged).output
    reference_tagged = sorted(tagged)

    stability_matches = [
        (item.key, item.original_index) for item in timsort_tagged
    ] == [
        (item.key, item.original_index) for item in reference_tagged
    ]

    return ReferenceComparisonReport(
        input_size=len(data),
        introsort_matches_reference=(introsort_res.output == reference_res.output),
        timsort_matches_reference=(timsort_res.output == reference_res.output),
        timsort_preserves_reference_stability=stability_matches,
        introsort_result=introsort_res,
        timsort_result=timsort_res,
        reference_result=reference_res,
    )


def generate_pattern_dataset(pattern: str, size: int, seed: int = 573) -> list[int]:
    rng = random.Random(seed + size)
    if pattern == "sorted":
        return list(range(size))
    if pattern == "reverse_sorted":
        return list(range(size, 0, -1))
    if pattern == "nearly_sorted":
        arr = list(range(size))
        swaps = max(1, size // 20)
        for _ in range(swaps):
            i = rng.randrange(size)
            j = rng.randrange(size)
            arr[i], arr[j] = arr[j], arr[i]
        return arr
    if pattern == "random":
        return [rng.randint(-size * 2, size * 2) for _ in range(size)]
    if pattern == "duplicates":
        return [rng.randint(0, max(1, size // 10)) for _ in range(size)]
    if pattern == "staircase":
        step = max(4, size // 10)
        data: list[int] = []
        block = 0
        while len(data) < size:
            run_len = min(step, size - len(data))
            start = (9 - (block % 10)) * step * 2
            data.extend(range(start, start + run_len))
            block += 1
        return data
    raise ValueError(f"Unknown pattern: {pattern}")


def run_reference_benchmark_suite(
    sizes: Sequence[int] = (100, 1000, 5000),
    patterns: Sequence[str] = (
        "sorted",
        "reverse_sorted",
        "nearly_sorted",
        "random",
        "duplicates",
        "staircase",
    ),
    seed: int = 573,
) -> list[BenchmarkRow]:
    rows: list[BenchmarkRow] = []
    for size in sizes:
        for pattern in patterns:
            dataset = generate_pattern_dataset(pattern, size, seed=seed)
            report = compare_with_python_reference(dataset)

            for algo_name, res, matches, stable_ok in (
                (
                    "IntroSort",
                    report.introsort_result,
                    report.introsort_matches_reference,
                    False,
                ),
                (
                    "TimSort",
                    report.timsort_result,
                    report.timsort_matches_reference,
                    report.timsort_preserves_reference_stability,
                ),
                (
                    "Python Reference",
                    report.reference_result,
                    True,
                    True,
                ),
            ):
                elapsed_ms = (res.elapsed_seconds or 0.0) * 1000.0
                rows.append(
                    BenchmarkRow(
                        pattern=pattern,
                        size=size,
                        algorithm=algo_name,
                        comparisons=res.metrics.comparisons,
                        swaps=res.metrics.swaps,
                        writes=res.metrics.writes,
                        recursive_calls=res.metrics.recursive_calls,
                        elapsed_ms=round(elapsed_ms, 4),
                        matches_reference=matches,
                        stable_match=stable_ok,
                        extra=dict(res.metrics.extra),
                    )
                )
    return rows


def export_comparison_results(
    rows: Sequence[BenchmarkRow],
    output_dir: str | Path = "benchmark-output",
) -> dict[str, Path]:
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    csv_path = out_path / "hybrid_sorting_comparison.csv"
    json_path = out_path / "hybrid_sorting_comparison.json"
    md_path = out_path / "hybrid_sorting_comparison.md"

    with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(
            [
                "pattern",
                "size",
                "algorithm",
                "comparisons",
                "swaps",
                "writes",
                "recursive_calls",
                "elapsed_ms",
                "matches_reference",
                "stable_match",
            ]
        )
        for row in rows:
            writer.writerow(
                [
                    row.pattern,
                    row.size,
                    row.algorithm,
                    row.comparisons,
                    row.swaps,
                    row.writes,
                    row.recursive_calls,
                    f"{row.elapsed_ms:.4f}",
                    row.matches_reference,
                    row.stable_match,
                ]
            )

    with json_path.open("w", encoding="utf-8") as json_file:
        json.dump([asdict(row) for row in rows], json_file, indent=2)

    md_lines = [
        "# Hybrid Sorting Benchmark and Reference Comparison Results",
        "",
        "| Pattern | Size (n) | Algorithm | Comparisons | Swaps | Writes | Recursive Calls | Time (ms) | Correct | Stable Match |",
        "|---|---:|---|---:|---:|---:|---:|---:|:---:|:---:|",
    ]
    for row in rows:
        md_lines.append(
            f"| `{row.pattern}` | {row.size} | {row.algorithm} | {row.comparisons} | "
            f"{row.swaps} | {row.writes} | {row.recursive_calls} | {row.elapsed_ms:.4f} | "
            f"{'Yes' if row.matches_reference else 'No'} | {'Yes' if row.stable_match else 'No'} |"
        )
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return {"csv": csv_path, "json": json_path, "markdown": md_path}
