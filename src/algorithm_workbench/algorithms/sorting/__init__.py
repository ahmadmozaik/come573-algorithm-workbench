"""Comparison, non-comparison, and hybrid sorting algorithms."""

from algorithm_workbench.algorithms.sorting.introsort import (
    DEFAULT_THRESHOLD,
    INTROSORT_METADATA,
    IntroSort,
    compute_max_depth,
    introsort,
)
from algorithm_workbench.algorithms.sorting.reference import (
    PYTHON_REFERENCE_METADATA,
    ReferenceComparisonReport,
    compare_with_python_reference,
    python_reference_sort,
)
from algorithm_workbench.algorithms.sorting.timsort import (
    DEFAULT_MIN_GALLOP,
    DEFAULT_MIN_MERGE,
    TIMSORT_METADATA,
    TimSort,
    compute_min_run,
    timsort,
)

__all__ = [
    "DEFAULT_MIN_GALLOP",
    "DEFAULT_MIN_MERGE",
    "DEFAULT_THRESHOLD",
    "INTROSORT_METADATA",
    "IntroSort",
    "PYTHON_REFERENCE_METADATA",
    "ReferenceComparisonReport",
    "TIMSORT_METADATA",
    "TimSort",
    "compare_with_python_reference",
    "compute_max_depth",
    "compute_min_run",
    "introsort",
    "python_reference_sort",
    "timsort",
]
