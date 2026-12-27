"""Candy Crush Saga physics, rules, and combo simulation engine."""

from .combos import classify_combo, pick_fish_targets, trace_line_hits
from .models import (
    BASIC_COLORS,
    IMMOVABLE_BLOCKERS,
    BlockerType,
    BoardState,
    CandyColor,
    Cell,
    LevelGoal,
    Move,
    ObjectiveMode,
    SimulationResult,
    SpecialType,
)
from .rules import (
    MatchGroup,
    determine_special_creation,
    find_match_groups,
    generate_legal_moves,
    is_legal_swap,
)
from .simulator import simulate_move

__all__ = [
    "BASIC_COLORS",
    "IMMOVABLE_BLOCKERS",
    "BlockerType",
    "BoardState",
    "CandyColor",
    "Cell",
    "LevelGoal",
    "MatchGroup",
    "Move",
    "ObjectiveMode",
    "SimulationResult",
    "SpecialType",
    "classify_combo",
    "determine_special_creation",
    "find_match_groups",
    "generate_legal_moves",
    "is_legal_swap",
    "pick_fish_targets",
    "simulate_move",
    "trace_line_hits",
]
