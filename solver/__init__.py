"""Strategic lookahead search, normalized scoring, and Turkish move explanations."""

from .evaluator import SubScores, evaluate_move
from .explainer import build_explanation_tr
from .search import BeamSearchSolver, MoveRecommendation
from .strategies import STRATEGY_PROFILES, StrategyWeights, get_strategy_weights

__all__ = [
    "STRATEGY_PROFILES",
    "BeamSearchSolver",
    "MoveRecommendation",
    "StrategyWeights",
    "SubScores",
    "build_explanation_tr",
    "evaluate_move",
    "get_strategy_weights",
]
