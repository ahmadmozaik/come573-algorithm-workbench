from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import random
from typing import Any, Sequence

from team_workbench.models import DataFeatures, Dataset, DatasetProfile, SearchTarget

PROFILE_VERSION = "1.0"

# Table 3.2 primary sorting distributions
DIST_UNIFORM_RANDOM = "uniform_random"
DIST_ALREADY_SORTED = "already_sorted"
DIST_REVERSE_SORTED = "reverse_sorted"
DIST_NEARLY_SORTED = "nearly_sorted"
DIST_DUPLICATE_HEAVY = "duplicate_heavy"
DIST_BOUNDED_RANGE = "bounded_range"

PRIMARY_SORTING_DISTRIBUTIONS = (
    DIST_UNIFORM_RANDOM,
    DIST_ALREADY_SORTED,
    DIST_REVERSE_SORTED,
    DIST_NEARLY_SORTED,
    DIST_DUPLICATE_HEAVY,
    DIST_BOUNDED_RANGE,
)

# Table 3.2 sizes
CORE_SORTING_SIZES = (100, 1_000, 5_000, 10_000)
EXTENDED_SORTING_SIZES = (50_000, 100_000)

# Table 3.2 searching target modes
TARGET_FIRST = "first"
TARGET_MIDDLE = "middle"
TARGET_LAST = "last"
TARGET_PRESENT = "present"
TARGET_ABSENT = "absent"
TARGET_DUPLICATE = "duplicate"

SEARCH_TARGET_MODES = (
    TARGET_FIRST,
    TARGET_MIDDLE,
    TARGET_LAST,
    TARGET_PRESENT,
    TARGET_ABSENT,
    TARGET_DUPLICATE,
)


def _is_true_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def compute_dataset_hash(values: Sequence[Any]) -> str:
    """Deterministic SHA-256 content hash for AT-06 reproducibility."""
    payload = json.dumps(list(values), separators=(",", ":"), ensure_ascii=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def profile_values(values: Sequence[Any]) -> DataFeatures:
    """Inspect a sequence and compute Section 3.4 & 3.6 dataset features."""
    n = len(values)
    if n == 0:
        return DataFeatures(
            size=0,
            data_type="empty",
            is_all_int=True,
            is_sorted_ascending=True,
            is_sorted_descending=True,
            sortedness_ratio=1.0,
            run_count=0,
            mean_run_length=0.0,
            duplicate_ratio=0.0,
            min_value=None,
            max_value=None,
            key_range=0,
        )

    is_all_int = all(_is_true_int(v) for v in values)
    types = {type(v).__name__ for v in values}
    if is_all_int:
        data_type = "int"
    elif all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values):
        data_type = "float"
    elif len(types) == 1:
        data_type = next(iter(types))
    else:
        data_type = "mixed"

    if n == 1:
        val = values[0]
        return DataFeatures(
            size=1,
            data_type=data_type,
            is_all_int=is_all_int,
            is_sorted_ascending=True,
            is_sorted_descending=True,
            sortedness_ratio=1.0,
            run_count=1,
            mean_run_length=1.0,
            duplicate_ratio=0.0,
            min_value=val,
            max_value=val,
            key_range=1 if is_all_int else None,
        )

    asc_pairs = 0
    desc_pairs = 0
    for i in range(n - 1):
        if values[i] <= values[i + 1]:
            asc_pairs += 1
        if values[i] >= values[i + 1]:
            desc_pairs += 1

    # Count natural monotonic runs (TimSort-style ascending or strictly descending)
    run_count = 0
    idx = 0
    while idx < n:
        run_count += 1
        if idx + 1 >= n:
            break
        if values[idx + 1] < values[idx]:
            idx += 2
            while idx < n and values[idx] < values[idx - 1]:
                idx += 1
        else:
            idx += 2
            while idx < n and not (values[idx] < values[idx - 1]):
                idx += 1

    try:
        distinct = len(set(values))
        duplicate_ratio = (n - distinct) / n
    except TypeError:
        duplicate_ratio = 0.0

    min_val = min(values)
    max_val = max(values)
    key_range = (int(max_val) - int(min_val) + 1) if is_all_int else None

    return DataFeatures(
        size=n,
        data_type=data_type,
        is_all_int=is_all_int,
        is_sorted_ascending=(asc_pairs == n - 1),
        is_sorted_descending=(desc_pairs == n - 1),
        sortedness_ratio=round(asc_pairs / (n - 1), 6),
        run_count=run_count,
        mean_run_length=round(n / run_count, 4),
        duplicate_ratio=round(duplicate_ratio, 6),
        min_value=min_val,
        max_value=max_val,
        key_range=key_range,
    )


def build_dataset(
    values: Sequence[Any],
    *,
    generator_name: str,
    seed: int | None = None,
    distribution_params: dict[str, Any] | None = None,
    label: str | None = None,
) -> Dataset:
    tuple_vals = tuple(values)
    features = profile_values(tuple_vals)
    content_hash = compute_dataset_hash(tuple_vals)
    params = dict(distribution_params or {})
    dataset_id = f"{generator_name}_n{len(tuple_vals)}_s{seed}_{content_hash[:8]}"
    effective_label = label or f"{generator_name} (n={len(tuple_vals)})"
    profile = DatasetProfile(
        profile_version=PROFILE_VERSION,
        dataset_id=dataset_id,
        label=effective_label,
        generator_name=generator_name,
        seed=seed,
        size=len(tuple_vals),
        distribution_params=params,
        observed_features=features,
        content_hash=content_hash,
    )
    return Dataset(profile=profile, values=tuple_vals)


def generate_dataset(
    distribution: str,
    size: int,
    *,
    seed: int = 573,
    low: int | None = None,
    high: int | None = None,
    swap_fraction: float = 0.01,
    unique_values: int | None = None,
    bounded_max: int = 999,
) -> Dataset:
    """Generate a reproducible Table 3.2 dataset profile with deterministic seed and hash."""
    if size < 0:
        raise ValueError("size must be non-negative.")

    rng = random.Random(seed)
    params: dict[str, Any] = {}

    if distribution == DIST_UNIFORM_RANDOM:
        lo = -(size * 10) if low is None else low
        hi = (size * 10) if high is None else high
        params = {"low": lo, "high": hi}
        values = [rng.randint(lo, hi) for _ in range(size)]
    elif distribution == DIST_ALREADY_SORTED:
        lo = 0 if low is None else low
        params = {"start": lo}
        values = [lo + i for i in range(size)]
    elif distribution == DIST_REVERSE_SORTED:
        lo = 0 if low is None else low
        params = {"start": lo}
        values = [lo + (size - 1 - i) for i in range(size)]
    elif distribution == DIST_NEARLY_SORTED:
        # Table 3.2: Nearly sorted (1% random swaps)
        params = {"swap_fraction": swap_fraction}
        values = list(range(size))
        if size > 1:
            swaps = max(1, int(round(size * swap_fraction)))
            params["swap_count"] = swaps
            for _ in range(swaps):
                i = rng.randrange(size)
                j = rng.randrange(size)
                values[i], values[j] = values[j], values[i]
    elif distribution == DIST_DUPLICATE_HEAVY:
        k = max(2, min(20, max(2, size // 20))) if unique_values is None else max(1, unique_values)
        params = {"unique_values": k}
        values = [rng.randint(0, k - 1) for _ in range(size)]
    elif distribution == DIST_BOUNDED_RANGE:
        lo = 0 if low is None else low
        hi = bounded_max if high is None else high
        params = {"low": lo, "high": hi}
        values = [rng.randint(lo, hi) for _ in range(size)]
    else:
        raise ValueError(
            f"Unknown distribution '{distribution}'. "
            f"Choose from {PRIMARY_SORTING_DISTRIBUTIONS}."
        )

    return build_dataset(
        values,
        generator_name=distribution,
        seed=seed,
        distribution_params=params,
        label=f"{distribution} (n={size:,}, seed={seed})",
    )


def build_search_target(dataset: Dataset, mode: str, *, seed: int = 573) -> SearchTarget:
    """Create a Table 3.2 search target (first/middle/last/present/absent/duplicate)."""
    vals = dataset.values
    n = len(vals)
    if n == 0:
        return SearchTarget(mode=mode, value=0, expected_present=False, expected_first_index=-1)

    if mode == TARGET_FIRST:
        target = vals[0]
        return SearchTarget(mode=mode, value=target, expected_present=True, expected_first_index=0)
    if mode == TARGET_MIDDLE:
        mid = n // 2
        target = vals[mid]
        first = vals.index(target)
        return SearchTarget(
            mode=mode, value=target, expected_present=True, expected_first_index=first
        )
    if mode == TARGET_LAST:
        target = vals[-1]
        first = vals.index(target)
        return SearchTarget(
            mode=mode, value=target, expected_present=True, expected_first_index=first
        )
    if mode == TARGET_PRESENT:
        rng = random.Random(seed + n)
        target = vals[rng.randrange(n)]
        first = vals.index(target)
        return SearchTarget(
            mode=mode, value=target, expected_present=True, expected_first_index=first
        )
    if mode == TARGET_DUPLICATE:
        counts: dict[Any, int] = {}
        dup_val = None
        for v in vals:
            counts[v] = counts.get(v, 0) + 1
            if counts[v] >= 2:
                dup_val = v
                break
        target = vals[n // 2] if dup_val is None else dup_val
        first = vals.index(target)
        return SearchTarget(
            mode=mode, value=target, expected_present=True, expected_first_index=first
        )
    if mode == TARGET_ABSENT:
        if dataset.features.is_all_int and dataset.features.max_value is not None:
            target = int(dataset.features.max_value) + 1
        elif dataset.features.data_type == "float":
            target = float(dataset.features.max_value) + 1.0
        else:
            target = "__absent_target__"
        return SearchTarget(mode=mode, value=target, expected_present=False, expected_first_index=-1)

    raise ValueError(f"Unknown target mode '{mode}'. Choose from {SEARCH_TARGET_MODES}.")


def import_dataset_from_file(path: str | Path, *, label: str | None = None) -> Dataset:
    """FR-01: Import dataset from CSV or JSON and compute a versioned DatasetProfile."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Dataset file not found: {file_path}")

    suffix = file_path.suffix.lower()
    raw_values: list[Any] = []

    if suffix == ".json":
        payload = json.loads(file_path.read_text(encoding="utf-8"))
        if isinstance(payload, list):
            raw_values = payload
        elif isinstance(payload, dict) and isinstance(payload.get("values"), list):
            raw_values = payload["values"]
        else:
            raise ValueError("JSON dataset must be a list or an object with a 'values' list.")
    elif suffix == ".csv":
        with file_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            rows = [r for r in reader if r]
        for row_idx, row in enumerate(rows):
            for cell in row:
                token = cell.strip()
                if not token:
                    continue
                if row_idx == 0 and token.lower() in {"value", "values", "key", "data", "item"}:
                    continue
                try:
                    raw_values.append(int(token))
                except ValueError:
                    try:
                        raw_values.append(float(token))
                    except ValueError:
                        raw_values.append(token)
    else:
        raise ValueError("Only .csv and .json dataset imports are supported.")

    return build_dataset(
        raw_values,
        generator_name="imported_file",
        seed=None,
        distribution_params={"source": str(file_path.name)},
        label=label or f"imported:{file_path.name} (n={len(raw_values):,})",
    )
