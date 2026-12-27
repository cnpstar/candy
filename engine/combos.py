"""Special candy combo definitions, beam tracing, and deterministic Jelly Fish targeting."""

from __future__ import annotations

from .models import (
    BASIC_COLORS,
    BlockerType,
    BoardState,
    CandyColor,
    Cell,
    SpecialType,
)


def _is_striped(special: SpecialType) -> bool:
    return special in (SpecialType.STRIPED_H, SpecialType.STRIPED_V)


def classify_combo(c1: Cell, c2: Cell) -> str:
    """Return canonical combo code for swapping two swappable cells."""
    s1, s2 = c1.special, c2.special
    if s1 == SpecialType.NONE and s2 == SpecialType.NONE:
        return "NONE"

    if s1 == SpecialType.COLOR_BOMB and s2 == SpecialType.COLOR_BOMB:
        return "C+C"
    if s1 == SpecialType.COLOR_BOMB or s2 == SpecialType.COLOR_BOMB:
        other = s2 if s1 == SpecialType.COLOR_BOMB else s1
        if other == SpecialType.WRAPPED:
            return "C+W"
        if _is_striped(other):
            return "C+S"
        if other == SpecialType.JELLY_FISH:
            return "C+F"
        return "C+N"

    if s1 == SpecialType.WRAPPED and s2 == SpecialType.WRAPPED:
        return "W+W"
    if (s1 == SpecialType.WRAPPED and _is_striped(s2)) or (
        s2 == SpecialType.WRAPPED and _is_striped(s1)
    ):
        return "S+W"
    if _is_striped(s1) and _is_striped(s2):
        return "S+S"

    if s1 == SpecialType.JELLY_FISH and s2 == SpecialType.JELLY_FISH:
        return "F+F"
    if (s1 == SpecialType.JELLY_FISH and _is_striped(s2)) or (
        s2 == SpecialType.JELLY_FISH and _is_striped(s1)
    ):
        return "F+S"
    if (s1 == SpecialType.JELLY_FISH and s2 == SpecialType.WRAPPED) or (
        s2 == SpecialType.JELLY_FISH and s1 == SpecialType.WRAPPED
    ):
        return "F+W"

    return "NONE"


def trace_line_hits(
    board: BoardState,
    origin_r: int,
    origin_c: int,
    dr: int,
    dc: int,
) -> list[tuple[int, int]]:
    """Trace a striped beam from origin along (dr, dc).

    Passes over board holes; hits and stops on LICORICE_SWIRL cells so the swirl
    absorbs the beam and protects cells behind it.
    """
    hits: list[tuple[int, int]] = []
    r, c = origin_r + dr, origin_c + dc
    while board.in_bounds(r, c):
        cell = board.grid[r][c]
        if cell.is_hole:
            r += dr
            c += dc
            continue
        hits.append((r, c))
        if cell.blocker == BlockerType.LICORICE_SWIRL:
            break
        r += dr
        c += dc
    return hits


def get_row_beam_hits(board: BoardState, row: int, origin_c: int) -> list[tuple[int, int]]:
    hits: list[tuple[int, int]] = []
    if 0 <= row < board.rows:
        if 0 <= origin_c < board.cols and not board.grid[row][origin_c].is_hole:
            hits.append((row, origin_c))
        hits.extend(trace_line_hits(board, row, origin_c, 0, -1))
        hits.extend(trace_line_hits(board, row, origin_c, 0, 1))
    return hits


def get_col_beam_hits(board: BoardState, origin_r: int, col: int) -> list[tuple[int, int]]:
    hits: list[tuple[int, int]] = []
    if 0 <= col < board.cols:
        if 0 <= origin_r < board.rows and not board.grid[origin_r][col].is_hole:
            hits.append((origin_r, col))
        hits.extend(trace_line_hits(board, origin_r, col, -1, 0))
        hits.extend(trace_line_hits(board, origin_r, col, 1, 0))
    return hits


def get_square_hits(
    board: BoardState,
    center_r: int,
    center_c: int,
    radius: int,
) -> list[tuple[int, int]]:
    hits: list[tuple[int, int]] = []
    for r in range(center_r - radius, center_r + radius + 1):
        for c in range(center_c - radius, center_c + radius + 1):
            if board.in_bounds(r, c) and not board.grid[r][c].is_hole:
                hits.append((r, c))
    return hits


def find_color_positions(board: BoardState, color: CandyColor) -> list[tuple[int, int]]:
    if color not in BASIC_COLORS:
        return []
    return [
        (r, c)
        for r in range(board.rows)
        for c in range(board.cols)
        if not board.grid[r][c].is_hole
        and board.grid[r][c].blocker == BlockerType.NONE
        and not board.grid[r][c].is_ingredient
        and board.grid[r][c].special != SpecialType.COLOR_BOMB
        and board.grid[r][c].candy_color == color
    ]


def pick_fish_targets(
    board: BoardState,
    count: int = 1,
    exclude: set[tuple[int, int]] | None = None,
) -> list[tuple[int, int]]:
    """Deterministically select highest-priority Jelly Fish target cells."""
    excluded = exclude or set()
    candidates: list[tuple[tuple[int, int, int, int], tuple[int, int]]] = []
    for r in range(board.rows):
        for c in range(board.cols):
            if (r, c) in excluded:
                continue
            cell = board.grid[r][c]
            if cell.is_hole or cell.is_ingredient:
                continue
            if cell.bomb_timer is not None and cell.bomb_timer <= 3:
                prio = 100
            elif cell.bomb_timer is not None:
                prio = 85
            elif cell.jelly_layers >= 2:
                prio = 75
            elif cell.jelly_layers == 1:
                prio = 65
            elif cell.blocker in (BlockerType.CHOCOLATE, BlockerType.DARK_CHOCOLATE):
                prio = 55
            elif cell.blocker == BlockerType.FROSTING:
                prio = 45
            elif cell.locked:
                prio = 40
            elif cell.blocker == BlockerType.LICORICE_SWIRL:
                prio = 30
            elif cell.has_candy:
                prio = 10
            else:
                continue
            candidates.append(((prio, r, -c, -cell.blocker_layers), (r, c)))

    candidates.sort(key=lambda item: item[0], reverse=True)
    return [pos for _, pos in candidates[:count]]
