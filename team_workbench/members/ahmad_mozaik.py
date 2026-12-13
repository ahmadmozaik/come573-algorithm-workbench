from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Sequence


DEAL_LEFT_TO_RIGHT = "left_to_right"
DEAL_RIGHT_TO_LEFT = "right_to_left"
DEAL_DIRECTIONS = (DEAL_LEFT_TO_RIGHT, DEAL_RIGHT_TO_LEFT)

ORIENTATION_PRESERVED = "preserved"
ORIENTATION_REVERSED = "reversed"
PILE_ORIENTATIONS = (ORIENTATION_PRESERVED, ORIENTATION_REVERSED)

OUTER_ASCENDING = "ascending"
OUTER_DESCENDING = "descending"
OUTER_ORDERS = (OUTER_ASCENDING, OUTER_DESCENDING)

PLACEMENT_TOP = "top"
PLACEMENT_MIDDLE = "middle"
PLACEMENT_BOTTOM = "bottom"
SELECTED_PLACEMENTS = (PLACEMENT_TOP, PLACEMENT_MIDDLE, PLACEMENT_BOTTOM)

OUTCOME_UNIQUE = "unique"
OUTCOME_AMBIGUOUS = "ambiguous"


@dataclass(frozen=True)
class AburasConvention:
    """Formal dealing and collection convention for Section 3.3.1 & 3.12."""

    deal_direction: str = DEAL_LEFT_TO_RIGHT
    pile_orientation: str = ORIENTATION_PRESERVED
    outer_order: str = OUTER_ASCENDING
    selected_placement: str = PLACEMENT_MIDDLE

    def __post_init__(self) -> None:
        if self.deal_direction not in DEAL_DIRECTIONS:
            raise ValueError(f"deal_direction must be one of {DEAL_DIRECTIONS}.")
        if self.pile_orientation not in PILE_ORIENTATIONS:
            raise ValueError(f"pile_orientation must be one of {PILE_ORIENTATIONS}.")
        if self.outer_order not in OUTER_ORDERS:
            raise ValueError(f"outer_order must be one of {OUTER_ORDERS}.")
        if self.selected_placement not in SELECTED_PLACEMENTS:
            raise ValueError(f"selected_placement must be one of {SELECTED_PLACEMENTS}.")

    @property
    def label(self) -> str:
        return (
            f"deal={self.deal_direction}; piles={self.pile_orientation}; "
            f"outer={self.outer_order}; selected={self.selected_placement}"
        )

    def column_of(self, position: int) -> int:
        offset = position % 3
        return offset if self.deal_direction == DEAL_LEFT_TO_RIGHT else (2 - offset)

    def column_sizes(self, n: int) -> tuple[int, int, int]:
        dealt = tuple(len(range(offset, n, 3)) for offset in range(3))
        if self.deal_direction == DEAL_LEFT_TO_RIGHT:
            return dealt  # type: ignore[return-value]
        return dealt[::-1]  # type: ignore[return-value]

    def collection_order(self, selected: int) -> tuple[int, int, int]:
        if selected not in (0, 1, 2):
            raise ValueError("selected column must be 0, 1, or 2.")
        others = [c for c in (0, 1, 2) if c != selected]
        if self.outer_order == OUTER_DESCENDING:
            others.reverse()
        if self.selected_placement == PLACEMENT_TOP:
            return (selected, others[0], others[1])
        if self.selected_placement == PLACEMENT_BOTTOM:
            return (others[0], others[1], selected)
        return (others[0], selected, others[1])

    def collection_offset(self, sizes: Sequence[int], selected: int) -> int:
        offset = 0
        for col in self.collection_order(selected):
            if col == selected:
                break
            offset += sizes[col]
        return offset

    def transition(self, n: int, position: int) -> int:
        if not 0 <= position < n:
            raise ValueError("position must satisfy 0 <= position < n.")
        sizes = self.column_sizes(n)
        col = self.column_of(position)
        row = position // 3
        if self.pile_orientation == ORIENTATION_REVERSED:
            row = sizes[col] - 1 - row
        return self.collection_offset(sizes, col) + row

    def transition_table(self, n: int) -> list[int]:
        return [self.transition(n, pos) for pos in range(n)]

    def as_dict(self) -> dict[str, str]:
        return {
            "deal_direction": self.deal_direction,
            "pile_orientation": self.pile_orientation,
            "outer_order": self.outer_order,
            "selected_placement": self.selected_placement,
        }


STANDARD_CONVENTION = AburasConvention()


@dataclass(frozen=True)
class AburasRoundTrace:
    round_number: int
    columns: tuple[tuple[int, ...], ...]
    selected_column: int
    collection_order: tuple[int, int, int]
    deck: tuple[int, ...]
    position_before: int
    position_after: int


@dataclass(frozen=True)
class AburasAnalysis:
    n: int
    convention: AburasConvention
    column_sizes: tuple[int, int, int]
    position_sets: tuple[tuple[int, ...], ...]
    rounds: int
    terminal_positions: tuple[int, ...]
    fixed_positions: tuple[int, ...]
    information_rounds: int

    @property
    def converges_uniquely(self) -> bool:
        return len(self.terminal_positions) == 1

    @property
    def outcome(self) -> str:
        return OUTCOME_UNIQUE if self.converges_uniquely else OUTCOME_AMBIGUOUS

    @property
    def terminal_set_size(self) -> int:
        return len(self.terminal_positions)

    @property
    def explicit_movements(self) -> int:
        return 2 * self.n * self.rounds

    @property
    def index_only_steps(self) -> int:
        return self.rounds

    @property
    def auxiliary_space_slots(self) -> int:
        return self.n

    def as_dict(self) -> dict[str, Any]:
        return {
            "n": self.n,
            "n_mod_3": self.n % 3,
            **self.convention.as_dict(),
            "column_sizes": "/".join(str(s) for s in self.column_sizes),
            "rounds": self.rounds,
            "information_rounds": self.information_rounds,
            "outcome": self.outcome,
            "converges_uniquely": self.converges_uniquely,
            "terminal_set_size": self.terminal_set_size,
            "terminal_positions": list(self.terminal_positions),
            "fixed_positions": list(self.fixed_positions),
            "explicit_movements": self.explicit_movements,
            "index_only_steps": self.index_only_steps,
            "auxiliary_space_slots": self.auxiliary_space_slots,
        }


class AhmadMozaik:
    """Ahmad MOZAIK — Group Leader, Aburas Search Algorithm, and formalization."""

    member_name = "Ahmad MOZAIK"
    student_id = "264308902"

    # --- Exact submitted code from mozaik_aburas_search_advanced.py ---

    def _feedback_pile(self, data, target, first_index, stride, count, deck_start):
        """Return only the pile reply for the first matching original index."""
        candidates = range(first_index, first_index + stride * count, stride)
        for rank, index in enumerate(candidates):
            if data[index] == target:
                return (deck_start + rank) % 3
        return -1

    def aburas_search(self, data, target):
        """Return the first original index of target, or -1 if it is absent.

        After each reply the surviving cards are consecutive in the conceptual
        deck, and their original indices form an increasing arithmetic progression.
        A cyclic deal selects every third candidate. Collecting the chosen pile in
        the middle shifts its position without changing the candidates' order.
        This also works when the three piles have different sizes.
        """
        size = len(data)
        if size == 0:
            return -1

        deck_start = 0
        first_index = 0
        stride = 1
        count = size

        while True:
            selected = self._feedback_pile(data, target, first_index, stride, count, deck_start)
            if selected == -1:
                return -1

            skip = (selected - deck_start) % 3
            first_index += skip * stride
            count = 1 + (count - 1 - skip) // 3

            left_pile = 1 if selected == 0 else 0
            left_size = (size + 2 - left_pile) // 3
            deck_start = left_size + (deck_start + skip) // 3

            if count == 1:
                return first_index

            stride *= 3

    # --- Section 3.3.1 & 3.12 Formalization, Simulation & Generalization ---

    @staticmethod
    def all_conventions() -> tuple[AburasConvention, ...]:
        return tuple(
            AburasConvention(direction, orientation, outer, placement)
            for direction in DEAL_DIRECTIONS
            for orientation in PILE_ORIENTATIONS
            for outer in OUTER_ORDERS
            for placement in SELECTED_PLACEMENTS
        )

    @staticmethod
    def information_rounds(n: int) -> int:
        rounds = 0
        reach = 1
        while reach < n:
            reach *= 3
            rounds += 1
        return rounds

    @staticmethod
    def deal_columns(
        deck: Sequence[Any],
        convention: AburasConvention = STANDARD_CONVENTION,
    ) -> list[list[Any]]:
        dealt = [list(deck[offset::3]) for offset in range(3)]
        return dealt if convention.deal_direction == DEAL_LEFT_TO_RIGHT else dealt[::-1]

    @staticmethod
    def collect_columns(
        columns: Sequence[Sequence[Any]],
        selected: int,
        convention: AburasConvention = STANDARD_CONVENTION,
    ) -> list[Any]:
        deck: list[Any] = []
        reverse = convention.pile_orientation == ORIENTATION_REVERSED
        for col in convention.collection_order(selected):
            pile = columns[col]
            deck.extend(pile[::-1] if reverse else pile)
        return deck

    def analyze_aburas(
        self,
        n: int,
        convention: AburasConvention = STANDARD_CONVENTION,
    ) -> AburasAnalysis:
        """Analyze convergence, rounds, fixed positions, and terminal sets (Section 3.12)."""
        if n < 1:
            raise ValueError("n must be at least 1.")
        table = convention.transition_table(n)
        current = list(range(n))
        position_sets: list[tuple[int, ...]] = [tuple(current)]
        while True:
            nxt = sorted({table[pos] for pos in current})
            if nxt == current:
                break
            current = nxt
            position_sets.append(tuple(current))

        fixed = tuple(pos for pos in current if table[pos] == pos)
        return AburasAnalysis(
            n=n,
            convention=convention,
            column_sizes=convention.column_sizes(n),
            position_sets=tuple(position_sets),
            rounds=len(position_sets) - 1,
            terminal_positions=tuple(current),
            fixed_positions=fixed,
            information_rounds=self.information_rounds(n),
        )

    def simulate_aburas(
        self,
        n: int,
        start_position: int,
        rounds: int | None = None,
        convention: AburasConvention = STANDARD_CONVENTION,
    ) -> list[AburasRoundTrace]:
        """Explicitly deal and collect all n elements round-by-round for a target position."""
        if n < 1:
            raise ValueError("n must be at least 1.")
        if not 0 <= start_position < n:
            raise ValueError("start_position must satisfy 0 <= start_position < n.")
        if rounds is None:
            rounds = self.analyze_aburas(n, convention).rounds
        if rounds < 0:
            raise ValueError("rounds must be non-negative.")

        deck = list(range(n))
        target = deck[start_position]
        pos = start_position
        traces: list[AburasRoundTrace] = []
        for r in range(1, rounds + 1):
            cols = self.deal_columns(deck, convention)
            selected = next(idx for idx, pile in enumerate(cols) if target in pile)
            deck = self.collect_columns(cols, selected, convention)
            pos_after = deck.index(target)
            traces.append(
                AburasRoundTrace(
                    round_number=r,
                    columns=tuple(tuple(pile) for pile in cols),
                    selected_column=selected,
                    collection_order=convention.collection_order(selected),
                    deck=tuple(deck),
                    position_before=pos,
                    position_after=pos_after,
                )
            )
            pos = pos_after
        return traces

    def exhaustive_verify(
        self,
        n: int = 21,
        convention: AburasConvention = STANDARD_CONVENTION,
    ) -> dict[str, Any]:
        """Exhaustively test all n starting positions against the formal recurrence."""
        analysis = self.analyze_aburas(n, convention)
        final_positions: dict[int, int] = {}
        all_agree = True
        for start in range(n):
            traces = self.simulate_aburas(n, start, analysis.rounds, convention)
            final_pos = traces[-1].position_after if traces else start
            expected = start
            for _ in range(analysis.rounds):
                expected = convention.transition(n, expected)
            if final_pos != expected:
                all_agree = False
            final_positions[start] = final_pos

        unique_finals = sorted(set(final_positions.values()))
        return {
            "n": n,
            "convention": convention.label,
            "rounds": analysis.rounds,
            "converges_uniquely": len(unique_finals) == 1,
            "outcome": OUTCOME_UNIQUE if len(unique_finals) == 1 else OUTCOME_AMBIGUOUS,
            "terminal_positions": unique_finals,
            "all_match_formal_transition": all_agree,
            "explicit_movements": analysis.explicit_movements,
            "index_only_steps": analysis.index_only_steps,
            "final_positions_by_start": final_positions,
        }

    def sweep_aburas(
        self,
        sizes: Iterable[int],
        conventions: Iterable[AburasConvention] = (STANDARD_CONVENTION,),
    ) -> list[AburasAnalysis]:
        selected = tuple(conventions)
        return [self.analyze_aburas(n, conv) for n in sizes for conv in selected]
