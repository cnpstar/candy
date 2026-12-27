"""Match detection, legal move generation, and special candy creation rules."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .models import (
    BASIC_COLORS,
    BlockerType,
    BoardState,
    CandyColor,
    Cell,
    Move,
    SpecialType,
)


@dataclass(frozen=True)
class MatchGroup:
    color: CandyColor
    cells: frozenset[tuple[int, int]]
    max_h_run: int
    max_v_run: int
    intersections: frozenset[tuple[int, int]]
    longest_run_cells: tuple[tuple[int, int], ...]


def _is_special_combo_pair(c1: Cell, c2: Cell) -> bool:
    if not (c1.is_swappable and c2.is_swappable):
        return False
    if c1.is_special and c2.is_special:
        return True
    if c1.special == SpecialType.COLOR_BOMB and (c2.candy_color in BASIC_COLORS or c2.is_special):
        return True
    if c2.special == SpecialType.COLOR_BOMB and (c1.candy_color in BASIC_COLORS or c1.is_special):
        return True
    return False


def _has_match_at(board: BoardState, r: int, c: int) -> bool:
    cell = board.grid[r][c]
    if not cell.is_matchable_color:
        return False
    target = cell.candy_color

    # Horizontal run length through (r, c)
    h_count = 1
    cc = c - 1
    while cc >= 0 and board.grid[r][cc].is_matchable_color and board.grid[r][cc].candy_color == target:
        h_count += 1
        cc -= 1
    cc = c + 1
    while cc < board.cols and board.grid[r][cc].is_matchable_color and board.grid[r][cc].candy_color == target:
        h_count += 1
        cc += 1
    if h_count >= 3:
        return True

    # Vertical run length through (r, c)
    v_count = 1
    rr = r - 1
    while rr >= 0 and board.grid[rr][c].is_matchable_color and board.grid[rr][c].candy_color == target:
        v_count += 1
        rr -= 1
    rr = r + 1
    while rr < board.rows and board.grid[rr][c].is_matchable_color and board.grid[rr][c].candy_color == target:
        v_count += 1
        rr += 1
    return v_count >= 3


def is_legal_swap(board: BoardState, move: Move) -> bool:
    """Return True if swapping (r1, c1) and (r2, c2) is a legal Candy Crush move."""
    if not (board.in_bounds(move.r1, move.c1) and board.in_bounds(move.r2, move.c2)):
        return False
    if abs(move.r1 - move.r2) + abs(move.c1 - move.c2) != 1:
        return False

    c1 = board.grid[move.r1][move.c1]
    c2 = board.grid[move.r2][move.c2]
    if not (c1.is_swappable and c2.is_swappable):
        return False

    if _is_special_combo_pair(c1, c2):
        return True

    # Swapping two identical blockers/ingredients with no color match is useless
    c1.swap_content_with(c2)
    try:
        matched = _has_match_at(board, move.r1, move.c1) or _has_match_at(board, move.r2, move.c2)
    finally:
        c1.swap_content_with(c2)
    return matched


def generate_legal_moves(board: BoardState) -> list[Move]:
    """Generate all unique legal adjacent swaps on the board.

    Uses independent `if` checks for right and down neighbors so both horizontal
    and vertical moves originating from the same cell are preserved.
    """
    moves: list[Move] = []
    for r in range(board.rows):
        for c in range(board.cols):
            if c + 1 < board.cols:
                right_move = Move(r, c, r, c + 1)
                if is_legal_swap(board, right_move):
                    moves.append(right_move)
            if r + 1 < board.rows:
                down_move = Move(r, c, r + 1, c)
                if is_legal_swap(board, down_move):
                    moves.append(down_move)
    return moves


def find_match_groups(board: BoardState) -> list[MatchGroup]:
    """Find all simultaneous >=3 match runs and merge intersecting same-color runs."""
    h_runs: list[tuple[CandyColor, list[tuple[int, int]]]] = []
    v_runs: list[tuple[CandyColor, list[tuple[int, int]]]] = []

    # Horizontal runs
    for r in range(board.rows):
        c = 0
        while c < board.cols:
            cell = board.grid[r][c]
            if not cell.is_matchable_color:
                c += 1
                continue
            color = cell.candy_color
            start = c
            c += 1
            while (
                c < board.cols
                and board.grid[r][c].is_matchable_color
                and board.grid[r][c].candy_color == color
            ):
                c += 1
            if c - start >= 3:
                h_runs.append((color, [(r, cc) for cc in range(start, c)]))

    # Vertical runs
    for c in range(board.cols):
        r = 0
        while r < board.rows:
            cell = board.grid[r][c]
            if not cell.is_matchable_color:
                r += 1
                continue
            color = cell.candy_color
            start = r
            r += 1
            while (
                r < board.rows
                and board.grid[r][c].is_matchable_color
                and board.grid[r][c].candy_color == color
            ):
                r += 1
            if r - start >= 3:
                v_runs.append((color, [(rr, c) for rr in range(start, r)]))

    all_runs = [(color, "H", cells) for color, cells in h_runs] + [
        (color, "V", cells) for color, cells in v_runs
    ]
    if not all_runs:
        return []

    # Union-Find across runs of the same color that share a cell
    parent = list(range(len(all_runs)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    cell_owner: dict[tuple[CandyColor, tuple[int, int]], int] = {}
    for idx, (color, _orient, cells) in enumerate(all_runs):
        for pos in cells:
            key = (color, pos)
            if key in cell_owner:
                union(idx, cell_owner[key])
            else:
                cell_owner[key] = idx

    components: dict[int, list[tuple[CandyColor, str, list[tuple[int, int]]]]] = {}
    for idx, run in enumerate(all_runs):
        components.setdefault(find(idx), []).append(run)

    groups: list[MatchGroup] = []
    for comp_runs in components.values():
        color = comp_runs[0][0]
        h_cells: set[tuple[int, int]] = set()
        v_cells: set[tuple[int, int]] = set()
        all_cells: set[tuple[int, int]] = set()
        max_h = 0
        max_v = 0
        longest: list[tuple[int, int]] = []

        for _c, orient, cells in comp_runs:
            all_cells.update(cells)
            if orient == "H":
                h_cells.update(cells)
                if len(cells) > max_h:
                    max_h = len(cells)
            else:
                v_cells.update(cells)
                if len(cells) > max_v:
                    max_v = len(cells)
            if len(cells) > len(longest):
                longest = cells

        groups.append(
            MatchGroup(
                color=color,
                cells=frozenset(all_cells),
                max_h_run=max_h,
                max_v_run=max_v,
                intersections=frozenset(h_cells & v_cells),
                longest_run_cells=tuple(longest),
            )
        )

    return groups


def determine_special_creation(
    group: MatchGroup,
    swapped_positions: Optional[set[tuple[int, int]]] = None,
    swap_is_horizontal: Optional[bool] = None,
) -> tuple[SpecialType, Optional[tuple[int, int]]]:
    """Determine created special candy type and anchor position for a MatchGroup.

    Priority: COLOR_BOMB (straight 5+) > WRAPPED (T/L/+) > STRIPED (straight 4).
    """
    if group.max_h_run >= 5 or group.max_v_run >= 5:
        special = SpecialType.COLOR_BOMB
    elif group.max_h_run >= 3 and group.max_v_run >= 3:
        special = SpecialType.WRAPPED
    elif group.max_h_run == 4 or group.max_v_run == 4:
        if swap_is_horizontal is not None:
            special = SpecialType.STRIPED_H if swap_is_horizontal else SpecialType.STRIPED_V
        else:
            special = SpecialType.STRIPED_V if group.max_v_run == 4 else SpecialType.STRIPED_H
    else:
        return SpecialType.NONE, None

    # Choose placement position deterministically
    anchor: Optional[tuple[int, int]] = None
    if swapped_positions:
        in_group = sorted(group.cells & swapped_positions)
        if in_group:
            anchor = in_group[0]
    if anchor is None and special == SpecialType.WRAPPED and group.intersections:
        anchor = sorted(group.intersections)[0]
    if anchor is None and group.longest_run_cells:
        anchor = group.longest_run_cells[len(group.longest_run_cells) // 2]
    elif anchor is None:
        anchor = sorted(group.cells)[0]
    return special, anchor


def has_special_combo_opportunity(board: BoardState) -> Optional[Move]:
    """Return a legal adjacent Special+Special (or ColorBomb+Special) move if one exists."""
    for r in range(board.rows):
        for c in range(board.cols):
            cell = board.grid[r][c]
            if not (cell.is_swappable and cell.is_special):
                continue
            if c + 1 < board.cols:
                other = board.grid[r][c + 1]
                if other.is_swappable and other.is_special:
                    return Move(r, c, r, c + 1)
            if r + 1 < board.rows:
                other = board.grid[r + 1][c]
                if other.is_swappable and other.is_special:
                    return Move(r, c, r + 1, c)
    return None
