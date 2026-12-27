"""Normalized sub-score evaluation, emergency bomb priority, and combo preservation."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Optional

from engine.models import (
    BASIC_COLORS,
    BoardState,
    CandyColor,
    LevelGoal,
    Move,
    ObjectiveMode,
    SimulationResult,
    SpecialType,
)
from engine.rules import generate_legal_moves, has_special_combo_opportunity
from .strategies import get_strategy_weights

COMBO_VALUES: dict[str, float] = {
    "C+C": 1.00,
    "C+W": 0.96,
    "C+S": 0.92,
    "C+F": 0.85,
    "W+W": 0.84,
    "S+W": 0.88,
    "S+S": 0.72,
    "C+N": 0.76,
    "F+W": 0.70,
    "F+S": 0.68,
    "F+F": 0.60,
}

SPECIAL_CREATED_VALUES: dict[SpecialType, float] = {
    SpecialType.COLOR_BOMB: 0.78,
    SpecialType.WRAPPED: 0.52,
    SpecialType.STRIPED_H: 0.36,
    SpecialType.STRIPED_V: 0.36,
    SpecialType.JELLY_FISH: 0.30,
}


def _clamp01(value: float) -> float:
    if value <= 0.0:
        return 0.0
    if value >= 1.0:
        return 1.0
    return value


@dataclass(frozen=True)
class SubScores:
    goal_progress: float
    special_combo: float
    cascade_potential: float
    blocker_damage: float
    setup_potential: float

    def as_dict(self) -> dict[str, float]:
        return {
            "goal_progress": round(self.goal_progress, 3),
            "special_combo": round(self.special_combo, 3),
            "cascade_potential": round(self.cascade_potential, 3),
            "blocker_damage": round(self.blocker_damage, 3),
            "setup_potential": round(self.setup_potential, 3),
        }


@dataclass(frozen=True)
class EvaluationResult:
    score: float
    sub_scores: SubScores
    emergency_tier: int
    combo_waste_penalty: float
    notes: tuple[str, ...] = ()


def _fast_row_col_density(board: BoardState) -> float:
    """Measure max same-color clustering across rows/cols (setup signal)."""
    if board.rows == 0 or board.cols == 0:
        return 0.0
    best_ratio = 0.0
    for r in range(board.rows):
        counts: Counter[CandyColor] = Counter()
        active = 0
        for c in range(board.cols):
            cell = board.grid[r][c]
            if cell.is_matchable_color:
                counts[cell.candy_color] += 1
                active += 1
        if active >= 3 and counts:
            ratio = counts.most_common(1)[0][1] / max(active, 1)
            if ratio > best_ratio:
                best_ratio = ratio
    for c in range(board.cols):
        counts = Counter()
        active = 0
        for r in range(board.rows):
            cell = board.grid[r][c]
            if cell.is_matchable_color:
                counts[cell.candy_color] += 1
                active += 1
        if active >= 3 and counts:
            ratio = counts.most_common(1)[0][1] / max(active, 1)
            if ratio > best_ratio:
                best_ratio = ratio
    return _clamp01(best_ratio)


def _quick_max_run_at(board: BoardState, r: int, c: int) -> tuple[int, int]:
    cell = board.grid[r][c]
    if not cell.is_matchable_color:
        return 0, 0
    color = cell.candy_color
    h = 1
    cc = c - 1
    while cc >= 0 and board.grid[r][cc].is_matchable_color and board.grid[r][cc].candy_color == color:
        h += 1
        cc -= 1
    cc = c + 1
    while cc < board.cols and board.grid[r][cc].is_matchable_color and board.grid[r][cc].candy_color == color:
        h += 1
        cc += 1
    v = 1
    rr = r - 1
    while rr >= 0 and board.grid[rr][c].is_matchable_color and board.grid[rr][c].candy_color == color:
        v += 1
        rr -= 1
    rr = r + 1
    while rr < board.rows and board.grid[rr][c].is_matchable_color and board.grid[rr][c].candy_color == color:
        v += 1
        rr += 1
    return h, v


def _estimate_setup_potential(board: BoardState, legal_moves: Optional[list[Move]] = None) -> float:
    moves = legal_moves if legal_moves is not None else generate_legal_moves(board)
    mobility = _clamp01(len(moves) / 10.0)
    combo_ready = 0.42 if has_special_combo_opportunity(board) is not None else 0.0

    # Check if next turn already holds 4/T/L/5 setup opportunities
    best_next_special = 0.0
    for mv in moves[:24]:
        c1 = board.grid[mv.r1][mv.c1]
        c2 = board.grid[mv.r2][mv.c2]
        if c1.is_special and c2.is_special:
            best_next_special = max(best_next_special, 0.50)
            continue
        c1.swap_content_with(c2)
        try:
            for rr, cc in ((mv.r1, mv.c1), (mv.r2, mv.c2)):
                h, v = _quick_max_run_at(board, rr, cc)
                if h >= 5 or v >= 5:
                    best_next_special = max(best_next_special, 0.48)
                elif h >= 3 and v >= 3:
                    best_next_special = max(best_next_special, 0.34)
                elif h == 4 or v == 4:
                    best_next_special = max(best_next_special, 0.24)
        finally:
            c1.swap_content_with(c2)

    density = _fast_row_col_density(board)
    return _clamp01(0.20 * mobility + 0.35 * density + combo_ready + best_next_special)


def _compute_goal_progress(
    before: BoardState,
    move: Move,
    sim: SimulationResult,
    goal: LevelGoal,
) -> float:
    mode = goal.mode
    if mode == ObjectiveMode.JELLY:
        raw = (sim.jelly_cleared * 0.20) + (sim.jelly_corner_cleared * 0.16)
        raw += sim.candies_cleared * 0.015
        return _clamp01(raw)

    if mode == ObjectiveMode.INGREDIENTS:
        ing_cols = {c for _r, c in before.ingredient_positions()}
        raw = (sim.ingredients_collected * 0.65) + (sim.ingredient_drop_distance * 0.24)
        if not move.is_horizontal and move.c1 in ing_cols:
            raw += 0.18
        if sim.blockers_damaged > 0 and move.c1 in ing_cols:
            raw += 0.12
        return _clamp01(raw)

    if mode == ObjectiveMode.ORDER:
        target_colors = goal.order_colors
        target_specials = goal.order_specials
        raw = 0.0
        if target_colors:
            matched_color_total = sum(sim.color_cleared_counts.get(col, 0) for col in target_colors)
            raw += matched_color_total * 0.10
        else:
            raw += sim.candies_cleared * 0.03
        if target_specials:
            created_hit = sum(1 for sp in sim.specials_created if sp in target_specials)
            triggered_hit = sum(1 for sp in sim.specials_triggered if sp in target_specials)
            raw += (created_hit + triggered_hit) * 0.35
        else:
            raw += (len(sim.specials_created) + len(sim.specials_triggered)) * 0.18
        return _clamp01(raw)

    if mode == ObjectiveMode.BLOCKERS:
        raw = (
            sim.blockers_damaged * 0.22
            + sim.chocolate_cleared * 0.28
            + sim.locks_broken * 0.22
        )
        if sim.chocolate_would_spread:
            raw -= 0.18
        return _clamp01(raw)

    # GENERAL mode balances cleared candies, cascades, and jelly/blocker side value
    raw = (
        sim.candies_cleared * 0.04
        + sim.jelly_cleared * 0.08
        + sim.blockers_damaged * 0.08
        + sim.bombs_defused * 0.25
    )
    return _clamp01(raw)


def _compute_special_combo(sim: SimulationResult) -> float:
    raw = COMBO_VALUES.get(sim.combo_type, 0.0)
    for sp in sim.specials_created:
        raw += SPECIAL_CREATED_VALUES.get(sp, 0.0)
    for sp in sim.specials_triggered:
        if sim.combo_type == "NONE":
            raw += SPECIAL_CREATED_VALUES.get(sp, 0.0) * 0.65
    return _clamp01(raw)


def _compute_cascade_potential(before: BoardState, sim: SimulationResult) -> float:
    depth_norm = (sim.deepest_cleared_row + 1) / max(before.rows, 1)
    cascade_norm = sim.cascade_steps * 0.28
    # Reward vertical clears slightly more for bringing down unknown/top columns
    clear_bonus = min(sim.candies_cleared / 25.0, 0.35)
    return _clamp01(0.45 * depth_norm + cascade_norm + 0.25 * clear_bonus)


def _compute_blocker_damage(before: BoardState, sim: SimulationResult) -> float:
    raw = (
        sim.blockers_damaged * 0.24
        + sim.chocolate_cleared * 0.30
        + sim.locks_broken * 0.22
        + sim.bombs_defused * 0.30
    )
    if sim.chocolate_would_spread:
        raw = max(0.0, raw - 0.25)
    elif before.count_chocolate() > 0 and sim.chocolate_cleared > 0:
        raw += 0.15
    return _clamp01(raw)


def _adjacent_special_cells(board: BoardState) -> set[tuple[int, int]]:
    pairs: set[tuple[int, int]] = set()
    for r in range(board.rows):
        for c in range(board.cols):
            cell = board.grid[r][c]
            if not (cell.is_swappable and cell.is_special):
                continue
            if c + 1 < board.cols:
                other = board.grid[r][c + 1]
                if other.is_swappable and other.is_special:
                    pairs.add((r, c))
                    pairs.add((r, c + 1))
            if r + 1 < board.rows:
                other = board.grid[r + 1][c]
                if other.is_swappable and other.is_special:
                    pairs.add((r, c))
                    pairs.add((r + 1, c))
    return pairs


def evaluate_move(
    before: BoardState,
    move: Move,
    sim: SimulationResult,
    goal: LevelGoal,
) -> EvaluationResult:
    """Compute normalized [0..1] sub-scores, bomb urgency tier, and combo preservation penalty."""
    if not sim.valid:
        return EvaluationResult(
            score=-1.0,
            sub_scores=SubScores(0.0, 0.0, 0.0, 0.0, 0.0),
            emergency_tier=-1,
            combo_waste_penalty=0.0,
        )

    min_before = before.min_bomb_timer()
    emergency_tier = 0
    if sim.bomb_exploded:
        emergency_tier = -1
    elif min_before is not None and min_before <= 3:
        if sim.bombs_defused > 0:
            emergency_tier = 2
        elif sim.min_remaining_bomb_timer is None or sim.min_remaining_bomb_timer > min_before - 1:
            emergency_tier = 2

    sub = SubScores(
        goal_progress=_compute_goal_progress(before, move, sim, goal),
        special_combo=_compute_special_combo(sim),
        cascade_potential=_compute_cascade_potential(before, sim),
        blocker_damage=_compute_blocker_damage(before, sim),
        setup_potential=_estimate_setup_potential(sim.board),
    )

    weights = get_strategy_weights(goal.mode)
    base_score = (
        sub.goal_progress * weights.goal_progress
        + sub.special_combo * weights.special_combo
        + sub.cascade_potential * weights.cascade_potential
        + sub.blocker_damage * weights.blocker_damage
        + sub.setup_potential * weights.setup_potential
    )

    # Combo preservation rule: penalize wasting an adjacent ready Special+Special combo
    notes: list[str] = []
    combo_waste_penalty = 0.0
    if emergency_tier < 2 and sim.combo_type in ("NONE", "C+N"):
        adj_specials = _adjacent_special_cells(before)
        if adj_specials:
            touches_special = (move.r1, move.c1) in adj_specials or (move.r2, move.c2) in adj_specials
            if touches_special and sim.combo_type == "NONE":
                combo_waste_penalty = 0.40
                notes.append("hazır özel komboyu bozar")
            elif len(adj_specials) >= 2:
                # Mild opportunity cost for ignoring an existing adjacent special+special combo
                # unless this move creates an even better special combo setup (e.g. Color Bomb)
                if SpecialType.COLOR_BOMB not in sim.specials_created:
                    combo_waste_penalty = 0.15
                    notes.append("mevcut özel kombo birleştirmesi bekleniyor")

    final_score = _clamp01(base_score - combo_waste_penalty)
    return EvaluationResult(
        score=final_score,
        sub_scores=sub,
        emergency_tier=emergency_tier,
        combo_waste_penalty=combo_waste_penalty,
        notes=tuple(notes),
    )
