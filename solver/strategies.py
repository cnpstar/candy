"""Normalized strategy weight profiles per Candy Crush Saga objective mode."""

from __future__ import annotations

from dataclasses import dataclass

from engine.models import ObjectiveMode


@dataclass(frozen=True)
class StrategyWeights:
    goal_progress: float
    special_combo: float
    cascade_potential: float
    blocker_damage: float
    setup_potential: float

    def total(self) -> float:
        return (
            self.goal_progress
            + self.special_combo
            + self.cascade_potential
            + self.blocker_damage
            + self.setup_potential
        )


# Every profile sums to 1.0 for transparent, balanced, non-inflated scoring.
STRATEGY_PROFILES: dict[ObjectiveMode, StrategyWeights] = {
    ObjectiveMode.JELLY: StrategyWeights(
        goal_progress=0.38,
        special_combo=0.22,
        cascade_potential=0.14,
        blocker_damage=0.14,
        setup_potential=0.12,
    ),
    ObjectiveMode.INGREDIENTS: StrategyWeights(
        goal_progress=0.40,
        special_combo=0.18,
        cascade_potential=0.14,
        blocker_damage=0.18,
        setup_potential=0.10,
    ),
    ObjectiveMode.ORDER: StrategyWeights(
        goal_progress=0.34,
        special_combo=0.28,
        cascade_potential=0.12,
        blocker_damage=0.10,
        setup_potential=0.16,
    ),
    ObjectiveMode.BLOCKERS: StrategyWeights(
        goal_progress=0.26,
        special_combo=0.20,
        cascade_potential=0.12,
        blocker_damage=0.30,
        setup_potential=0.12,
    ),
    ObjectiveMode.GENERAL: StrategyWeights(
        goal_progress=0.16,
        special_combo=0.30,
        cascade_potential=0.20,
        blocker_damage=0.14,
        setup_potential=0.20,
    ),
}


def get_strategy_weights(mode: ObjectiveMode) -> StrategyWeights:
    return STRATEGY_PROFILES.get(mode, STRATEGY_PROFILES[ObjectiveMode.GENERAL])
