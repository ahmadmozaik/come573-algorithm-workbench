from __future__ import annotations

from typing import Sequence

from team_workbench.members import (
    AhmadMozaik,
    Husna,
    Kerem,
    Mahmoud,
    Mustafa,
    Nisa,
    Zoona,
)
from team_workbench.models import (
    FAMILY_COMPARISON,
    FAMILY_HYBRID,
    FAMILY_NON_COMPARISON,
    FAMILY_SEARCH,
    KEY_DOMAIN_COMPARABLE,
    KEY_DOMAIN_INTEGER,
    TASK_SEARCHING,
    TASK_SORTING,
    TASKS,
    VARIANT_STANDARD,
    VARIANT_WITH_SORTING_COST,
    AlgorithmSpec,
    Constraints,
    DataFeatures,
    EligibilityResult,
)


class AlgorithmRegistry:
    """Section 3.2 & 3.3 Algorithm Registry backed directly by the 7 team member classes."""

    def __init__(self) -> None:
        self.mahmoud = Mahmoud()
        self.nisa = Nisa()
        self.husna = Husna()
        self.kerem = Kerem()
        self.mustafa = Mustafa()
        self.ahmad_mozaik = AhmadMozaik()
        self.zoona = Zoona(
            algorithms={
                "insertion": self.mahmoud.insertion_sort,
                "counting": self.husna.counting_sort,
            }
        )

        self._specs: tuple[AlgorithmSpec, ...] = (
            # --- Search algorithms ---
            AlgorithmSpec(
                key="linear_search",
                name="Linear Search",
                owner=self.mustafa.member_name,
                owner_class="Mustafa",
                task=TASK_SEARCHING,
                family=FAMILY_SEARCH,
                callable_fn=self.mustafa.linear_search,
                best_time="O(1)",
                average_time="O(n)",
                worst_time="O(n)",
                auxiliary_space="O(1)",
                stable=None,
                in_place=True,
                requires_sorted_input=False,
                key_condition="No order required",
                movement_definition="0 (read-only sequential scan)",
            ),
            AlgorithmSpec(
                key="binary_search",
                name="Binary Search",
                owner=self.mustafa.member_name,
                owner_class="Mustafa",
                task=TASK_SEARCHING,
                family=FAMILY_SEARCH,
                callable_fn=self.mustafa.binary_search,
                best_time="O(1)",
                average_time="O(log n)",
                worst_time="O(log n)",
                auxiliary_space="O(1)",
                stable=None,
                in_place=True,
                requires_sorted_input=True,
                key_condition="Sorted input required",
                movement_definition="0 (read-only halving; sorting moves tracked separately when sorting cost included)",
            ),
            AlgorithmSpec(
                key="aburas_search",
                name="Aburas Search",
                owner=self.ahmad_mozaik.member_name,
                owner_class="AhmadMozaik",
                task=TASK_SEARCHING,
                family=FAMILY_SEARCH,
                callable_fn=self.ahmad_mozaik.aburas_search,
                best_time="O(log3 n) rounds",
                average_time="O(n log3 n) explicit / O(n) simulated oracle",
                worst_time="O(n log3 n) explicit / O(n) simulated oracle",
                auxiliary_space="O(1) implicit / O(n) explicit deal",
                stable=None,
                in_place=True,
                requires_sorted_input=False,
                key_condition="Deal order, indexing",
                evaluated_separately=True,
                movement_definition="2 * n * rounds for explicit dealing; 0 array writes in implicit arithmetic-progression mode",
            ),
            # --- Simple comparison-based sorting (Mahmoud) ---
            AlgorithmSpec(
                key="selection_sort",
                name="Selection Sort",
                owner=self.mahmoud.member_name,
                owner_class="Mahmoud",
                task=TASK_SORTING,
                family=FAMILY_COMPARISON,
                callable_fn=self.mahmoud.selection_sort,
                best_time="O(n^2)",
                average_time="O(n^2)",
                worst_time="O(n^2)",
                auxiliary_space="O(1)",
                stable=False,
                in_place=True,
                requires_sorted_input=False,
                key_condition="In-place; normally unstable",
                scalable=False,
                movement_definition="element swaps (2 list writes per swap)",
            ),
            AlgorithmSpec(
                key="bubble_sort",
                name="Bubble Sort",
                owner=self.mahmoud.member_name,
                owner_class="Mahmoud",
                task=TASK_SORTING,
                family=FAMILY_COMPARISON,
                callable_fn=self.mahmoud.bubble_sort,
                best_time="O(n)",
                average_time="O(n^2)",
                worst_time="O(n^2)",
                auxiliary_space="O(1)",
                stable=True,
                in_place=True,
                requires_sorted_input=False,
                key_condition="Stable; adaptive with early exit",
                adaptive=True,
                scalable=False,
                movement_definition="adjacent swaps (2 list writes per swap)",
            ),
            AlgorithmSpec(
                key="insertion_sort",
                name="Insertion Sort",
                owner=self.mahmoud.member_name,
                owner_class="Mahmoud",
                task=TASK_SORTING,
                family=FAMILY_COMPARISON,
                callable_fn=self.mahmoud.insertion_sort,
                best_time="O(n)",
                average_time="O(n^2)",
                worst_time="O(n^2)",
                auxiliary_space="O(1)",
                stable=True,
                in_place=True,
                requires_sorted_input=False,
                key_condition="Stable and adaptive",
                adaptive=True,
                scalable=False,
                movement_definition="element shifts plus final key insertion writes",
            ),
            AlgorithmSpec(
                key="cycle_sort",
                name="Cycle Sort",
                owner=self.mahmoud.member_name,
                owner_class="Mahmoud",
                task=TASK_SORTING,
                family=FAMILY_COMPARISON,
                callable_fn=self.mahmoud.cycle_sort,
                best_time="O(n^2)",
                average_time="O(n^2)",
                worst_time="O(n^2)",
                auxiliary_space="O(1)",
                stable=False,
                in_place=True,
                requires_sorted_input=False,
                key_condition="Minimizes writes; normally unstable",
                scalable=False,
                movement_definition="direct cycle placements into final positions",
            ),
            # --- Efficient comparison-based sorting (Nisa) ---
            AlgorithmSpec(
                key="merge_sort",
                name="Merge Sort",
                owner=self.nisa.member_name,
                owner_class="Nisa",
                task=TASK_SORTING,
                family=FAMILY_COMPARISON,
                callable_fn=self.nisa.merge_sort,
                best_time="O(n log n)",
                average_time="O(n log n)",
                worst_time="O(n log n)",
                auxiliary_space="O(n)",
                stable=True,
                in_place=False,
                requires_sorted_input=False,
                key_condition="Stable; auxiliary storage",
                movement_definition="buffer writes plus copy-back writes during merges",
            ),
            AlgorithmSpec(
                key="quick_sort",
                name="Quick Sort",
                owner=self.nisa.member_name,
                owner_class="Nisa",
                task=TASK_SORTING,
                family=FAMILY_COMPARISON,
                callable_fn=self.nisa.quick_sort,
                best_time="O(n log n)",
                average_time="O(n log n)",
                worst_time="O(n^2)",
                auxiliary_space="O(log n)",
                stable=False,
                in_place=True,
                requires_sorted_input=False,
                key_condition="Median-of-three iterative 3-way partition",
                movement_definition="partition swaps (2 list writes per swap)",
            ),
            AlgorithmSpec(
                key="heap_sort",
                name="Heap Sort",
                owner=self.nisa.member_name,
                owner_class="Nisa",
                task=TASK_SORTING,
                family=FAMILY_COMPARISON,
                callable_fn=self.nisa.heap_sort,
                best_time="O(n log n)",
                average_time="O(n log n)",
                worst_time="O(n log n)",
                auxiliary_space="O(1)",
                stable=False,
                in_place=True,
                requires_sorted_input=False,
                key_condition="In-place; unstable",
                movement_definition="heap sift-down and root-extraction swaps (2 writes each)",
            ),
            AlgorithmSpec(
                key="three_way_merge_sort",
                name="3-way Merge Sort",
                owner=self.nisa.member_name,
                owner_class="Nisa",
                task=TASK_SORTING,
                family=FAMILY_COMPARISON,
                callable_fn=self.nisa.three_way_merge_sort,
                best_time="O(n log n)",
                average_time="O(n log n)",
                worst_time="O(n log n)",
                auxiliary_space="O(n)",
                stable=True,
                in_place=False,
                requires_sorted_input=False,
                key_condition="Stable if merge rule preserves ties",
                movement_definition="buffer writes plus copy-back writes across 3-way merges",
            ),
            # --- Non-comparison sorting (Husna — exact 2 submitted files only) ---
            AlgorithmSpec(
                key="counting_sort",
                name="Counting Sort",
                owner=self.husna.member_name,
                owner_class="Husna",
                task=TASK_SORTING,
                family=FAMILY_NON_COMPARISON,
                callable_fn=self.husna.counting_sort,
                best_time="O(n + k)",
                average_time="O(n + k)",
                worst_time="O(n + k)",
                auxiliary_space="O(n + k)",
                stable=False,
                in_place=False,
                requires_sorted_input=False,
                key_condition="Integer bounded range k",
                key_domain=KEY_DOMAIN_INTEGER,
                range_limited=True,
                movement_definition="n count increments plus n output materializations (value-rebuilding)",
            ),
            AlgorithmSpec(
                key="radix_sort",
                name="Radix Sort",
                owner=self.husna.member_name,
                owner_class="Husna",
                task=TASK_SORTING,
                family=FAMILY_NON_COMPARISON,
                callable_fn=self.husna.radix_sort,
                best_time="O(d(n + b))",
                average_time="O(d(n + b))",
                worst_time="O(d(n + b))",
                auxiliary_space="O(n + b)",
                stable=True,
                in_place=False,
                requires_sorted_input=False,
                key_condition="Integer digits; stable inner sort (base 10)",
                key_domain=KEY_DOMAIN_INTEGER,
                movement_definition="n writes per base-10 digit pass across positive/negative partitions",
            ),
            # --- Hybrid sorting (Kerem) ---
            AlgorithmSpec(
                key="introsort",
                name="IntroSort",
                owner=self.kerem.member_name,
                owner_class="Kerem",
                task=TASK_SORTING,
                family=FAMILY_HYBRID,
                callable_fn=self.kerem.introsort,
                best_time="O(n log n)",
                average_time="O(n log n)",
                worst_time="O(n log n)",
                auxiliary_space="O(log n)",
                stable=False,
                in_place=True,
                requires_sorted_input=False,
                key_condition="Quick + Heap + Insertion Sort (threshold=16)",
                movement_definition="partition swaps, heap swaps, and final insertion shifts/writes",
            ),
            AlgorithmSpec(
                key="timsort",
                name="TimSort",
                owner=self.kerem.member_name,
                owner_class="Kerem",
                task=TASK_SORTING,
                family=FAMILY_HYBRID,
                callable_fn=self.kerem.timsort,
                best_time="O(n)",
                average_time="O(n log n)",
                worst_time="O(n log n)",
                auxiliary_space="O(n)",
                stable=True,
                in_place=False,
                requires_sorted_input=False,
                key_condition="Stable; exploits natural runs with Galloping Mode",
                adaptive=True,
                movement_definition="run reversals, insertion extension shifts, and merge/gallop writes",
            ),
        )
        self._by_key = {spec.key: spec for spec in self._specs}

    def all_specs(self) -> tuple[AlgorithmSpec, ...]:
        return self._specs

    def for_task(self, task: str) -> tuple[AlgorithmSpec, ...]:
        if task not in TASKS:
            raise ValueError(f"task must be one of {TASKS}.")
        return tuple(s for s in self._specs if s.task == task)

    def keys(self, task: str | None = None) -> tuple[str, ...]:
        specs = self._specs if task is None else self.for_task(task)
        return tuple(s.key for s in specs)

    def get(self, key: str) -> AlgorithmSpec:
        if key not in self._by_key:
            raise KeyError(f"Unknown algorithm '{key}'. Available: {', '.join(self._by_key)}")
        return self._by_key[key]

    def sorting_callables(self, keys: Sequence[str] | None = None) -> dict[str, object]:
        specs = self.for_task(TASK_SORTING) if keys is None else [self.get(k) for k in keys]
        return {spec.key: spec.callable_fn for spec in specs}

    def members_summary(self) -> list[dict[str, object]]:
        return [
            {
                "class": "AhmadMozaik",
                "member": self.ahmad_mozaik.member_name,
                "role": "Group Leader, Aburas Search formalization & simulator",
                "methods": ["aburas_search", "analyze_aburas", "simulate_aburas", "exhaustive_verify", "sweep_aburas"],
            },
            {
                "class": "Mustafa",
                "member": self.mustafa.member_name,
                "role": "Linear Search & Binary Search",
                "methods": ["linear_search", "binary_search"],
            },
            {
                "class": "Mahmoud",
                "member": self.mahmoud.member_name,
                "role": "Selection, Bubble, Insertion, and Cycle Sort",
                "methods": ["selection_sort", "bubble_sort", "insertion_sort", "cycle_sort"],
            },
            {
                "class": "Nisa",
                "member": self.nisa.member_name,
                "role": "Merge, Quick, Heap, and 3-way Merge Sort",
                "methods": ["merge_sort", "quick_sort", "heap_sort", "three_way_merge_sort"],
            },
            {
                "class": "Husna",
                "member": self.husna.member_name,
                "role": "Counting Sort & Radix Sort",
                "methods": ["counting_sort", "radix_sort"],
            },
            {
                "class": "Kerem",
                "member": self.kerem.member_name,
                "role": "IntroSort, TimSort, and Python reference comparison",
                "methods": ["introsort", "timsort", "compare_with_python_reference"],
            },
            {
                "class": "Zoona",
                "member": self.zoona.member_name,
                "role": "Benchmarking, visualization, performance comparison, and recommendation",
                "methods": ["median_time", "peak_memory_kib", "benchmark", "doubling_check", "range_sensitivity", "compare_times", "plot_comparison", "features", "recommend", "recommender_eval"],
            },
        ]


def check_eligibility(
    spec: AlgorithmSpec,
    features: DataFeatures,
    constraints: Constraints,
    *,
    enforce_preferences: bool = False,
) -> EligibilityResult:
    """Evaluate hard preconditions (and optional stability constraint for Section 3.6)."""
    reasons: list[str] = []
    notes: list[str] = []
    variant = VARIANT_STANDARD

    # Integer-only key domain (Counting Sort, Radix Sort — AT-05)
    if spec.key_domain == KEY_DOMAIN_INTEGER and features.size > 0 and not features.is_all_int:
        reasons.append(
            f"{spec.name} requires integer keys, but dataset has data_type='{features.data_type}'."
        )

    # Bounded key range guard (Counting Sort — AT-05)
    if spec.range_limited and features.key_range is not None:
        if features.key_range > constraints.max_key_range:
            reasons.append(
                f"{spec.name} requires key range k <= {constraints.max_key_range:,}, "
                f"but dataset has k = {features.key_range:,}."
            )

    # Sorted precondition for Binary Search (AT-04)
    if spec.requires_sorted_input and not features.is_sorted_ascending:
        if constraints.include_sorting_cost:
            variant = VARIANT_WITH_SORTING_COST
            notes.append(
                "Input is unsorted; sorting cost is explicitly included before Binary Search."
            )
        else:
            reasons.append(
                f"{spec.name} requires ascending sorted input (or include_sorting_cost=True)."
            )

    # Stability hard constraint in recommender (Section 3.6)
    if enforce_preferences and spec.task == TASK_SORTING and constraints.require_stable:
        if spec.stable is not True:
            reasons.append(f"{spec.name} is not guaranteed stable while stability is mandatory.")

    return EligibilityResult(
        eligible=(len(reasons) == 0),
        variant=variant,
        reasons=tuple(reasons),
        notes=tuple(notes),
    )
