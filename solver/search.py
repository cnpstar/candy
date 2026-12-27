"""2-3 ply Beam Search move recommendation engine with deduplication and time budget."""

from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Optional

from engine.models import BoardState, LevelGoal, Move, SimulationResult, SpecialType
from engine.rules import generate_legal_moves
from engine.simulator import simulate_move
from .evaluator import SubScores, evaluate_move
from .explainer import build_explanation_tr

DEFAULT_DISCOUNT_2 = 0.65
DEFAULT_DISCOUNT_3 = 0.35


@dataclass
class MoveRecommendation:
    """Advisory recommendation contract (ready for optional future execution layers)."""

    rank: int
    move: Move
    total_score: float  # Scaled 0..100 for UI readability
    sub_scores: SubScores
    emergency_tier: int
    sim_result: SimulationResult
    followup_move: Optional[Move] = None
    followup_reason: Optional[str] = None
    explanation_tr: str = ""
    pixel_p1: Optional[tuple[int, int]] = None
    pixel_p2: Optional[tuple[int, int]] = None
    board_confidence: float = 1.0
    execution_mode: str = "advisory_only"


def _describe_followup(sim: SimulationResult, emergency_tier: int) -> Optional[str]:
    if emergency_tier == 2 and sim.bombs_defused > 0:
        return "bombayı imha eder"
    if sim.combo_type in ("C+C", "C+W", "C+S", "W+W", "S+W", "S+S"):
        return f"{sim.combo_type} kombosu kurar"
    if SpecialType.COLOR_BOMB in sim.specials_created:
        return "Renk Bombası kurar"
    if SpecialType.WRAPPED in sim.specials_created:
        return "Paketli şeker kurar"
    if SpecialType.STRIPED_H in sim.specials_created or SpecialType.STRIPED_V in sim.specials_created:
        return "Çizgili şeker kurar"
    if sim.ingredients_collected > 0:
        return "malzeme toplar"
    if sim.jelly_cleared >= 2:
        return f"{sim.jelly_cleared} jöle vurur"
    return None


class BeamSearchSolver:
    def __init__(
        self,
        beam_width: int = 14,
        max_depth: int = 3,
        time_budget_ms: float = 140.0,
    ) -> None:
        self.beam_width = max(1, beam_width)
        self.max_depth = max(1, min(3, max_depth))
        self.time_budget_ms = max(20.0, time_budget_ms)

    def recommend(
        self,
        board: BoardState,
        goal: Optional[LevelGoal] = None,
        top_k: int = 3,
        pixel_centers: Optional[list[list[tuple[int, int]]]] = None,
    ) -> list[MoveRecommendation]:
        active_goal = goal or LevelGoal()
        legal_moves = generate_legal_moves(board)
        if not legal_moves:
            return []

        start_t = time.perf_counter()
        deadline = start_t + (self.time_budget_ms / 1000.0)

        # Ply 1: evaluate all legal moves and deduplicate resulting board hashes
        ply1_candidates: list[dict] = []
        seen_hashes: dict[str, int] = {}

        for mv in legal_moves:
            sim1 = simulate_move(board, mv, active_goal)
            if not sim1.valid:
                continue
            ev1 = evaluate_move(board, mv, sim1, active_goal)
            h1 = sim1.board.board_hash()
            entry = {
                "move": mv,
                "sim1": sim1,
                "ev1": ev1,
                "hash1": h1,
                "best_total": ev1.score,
                "emergency_tier": ev1.emergency_tier,
                "followup_move": None,
                "followup_reason": None,
            }
            if h1 in seen_hashes:
                prev_idx = seen_hashes[h1]
                prev = ply1_candidates[prev_idx]
                if (entry["emergency_tier"], entry["best_total"]) > (
                    prev["emergency_tier"],
                    prev["best_total"],
                ):
                    ply1_candidates[prev_idx] = entry
            else:
                seen_hashes[h1] = len(ply1_candidates)
                ply1_candidates.append(entry)

        ply1_candidates.sort(
            key=lambda e: (e["emergency_tier"], e["ev1"].score),
            reverse=True,
        )

        # Ply 2 & optional Ply 3 beam search
        beam = ply1_candidates[: self.beam_width]
        if self.max_depth >= 2:
            ply2_tops: list[tuple[dict, BoardState, float, int]] = []
            for entry in beam:
                if time.perf_counter() >= deadline:
                    break
                if entry["emergency_tier"] < 0:
                    continue
                b1 = entry["sim1"].board
                next_moves = generate_legal_moves(b1)
                best_d2_val = 0.0
                best_d2_sim: Optional[SimulationResult] = None
                best_d2_move: Optional[Move] = None
                best_d2_tier = 0
                d2_seen: set[str] = set()

                for mv2 in next_moves:
                    if time.perf_counter() >= deadline:
                        break
                    sim2 = simulate_move(b1, mv2, active_goal)
                    if not sim2.valid:
                        continue
                    h2 = sim2.board.board_hash()
                    if h2 in d2_seen:
                        continue
                    d2_seen.add(h2)
                    ev2 = evaluate_move(b1, mv2, sim2, active_goal)
                    if ev2.emergency_tier > best_d2_tier or (
                        ev2.emergency_tier == best_d2_tier and ev2.score > best_d2_val
                    ):
                        best_d2_tier = ev2.emergency_tier
                        best_d2_val = ev2.score
                        best_d2_sim = sim2
                        best_d2_move = mv2

                if best_d2_sim is not None and best_d2_move is not None:
                    entry["best_total"] = entry["ev1"].score + DEFAULT_DISCOUNT_2 * best_d2_val
                    # If ply-1 didn't defuse a critical bomb directly, promote ply-2 defuse setup
                    if entry["emergency_tier"] == 0 and best_d2_tier == 2:
                        entry["emergency_tier"] = 1
                    reason = _describe_followup(best_d2_sim, best_d2_tier)
                    if reason is not None:
                        entry["followup_move"] = best_d2_move
                        entry["followup_reason"] = reason
                    ply2_tops.append((entry, best_d2_sim.board, best_d2_val, best_d2_tier))

            # Ply 3 on top 6 surviving branches if time budget allows
            if self.max_depth >= 3 and ply2_tops and time.perf_counter() < deadline:
                ply2_tops.sort(key=lambda t: (t[0]["emergency_tier"], t[0]["best_total"]), reverse=True)
                for entry, b2, _v2, _t2 in ply2_tops[:6]:
                    if time.perf_counter() >= deadline:
                        break
                    best_d3_val = 0.0
                    for mv3 in generate_legal_moves(b2)[:12]:
                        if time.perf_counter() >= deadline:
                            break
                        sim3 = simulate_move(b2, mv3, active_goal)
                        if not sim3.valid:
                            continue
                        ev3 = evaluate_move(b2, mv3, sim3, active_goal)
                        if ev3.score > best_d3_val:
                            best_d3_val = ev3.score
                    if best_d3_val > 0.0:
                        entry["best_total"] += DEFAULT_DISCOUNT_3 * best_d3_val

        ply1_candidates.sort(
            key=lambda e: (e["emergency_tier"], e["best_total"]),
            reverse=True,
        )

        # Normalize displayed score into 0..100 scale (max theoretical sum = 1 + 0.65 + 0.35 = 2.0)
        denom = 1.0 + (DEFAULT_DISCOUNT_2 if self.max_depth >= 2 else 0.0) + (
            DEFAULT_DISCOUNT_3 if self.max_depth >= 3 else 0.0
        )

        avg_conf = _mean_board_confidence(board)
        recommendations: list[MoveRecommendation] = []
        for idx, entry in enumerate(ply1_candidates[:top_k], start=1):
            mv: Move = entry["move"]
            sim1: SimulationResult = entry["sim1"]
            ev1 = entry["ev1"]
            scaled = max(0.0, min(100.0, (entry["best_total"] / denom) * 100.0))
            p1 = (
                pixel_centers[mv.r1][mv.c1]
                if pixel_centers is not None
                else None
            )
            p2 = (
                pixel_centers[mv.r2][mv.c2]
                if pixel_centers is not None
                else None
            )
            explanation = build_explanation_tr(
                mv,
                sim1,
                ev1.sub_scores,
                emergency_tier=entry["emergency_tier"],
                followup_reason=entry["followup_reason"],
            )
            recommendations.append(
                MoveRecommendation(
                    rank=idx,
                    move=mv,
                    total_score=round(scaled, 1),
                    sub_scores=ev1.sub_scores,
                    emergency_tier=entry["emergency_tier"],
                    sim_result=sim1,
                    followup_move=entry["followup_move"],
                    followup_reason=entry["followup_reason"],
                    explanation_tr=explanation,
                    pixel_p1=p1,
                    pixel_p2=p2,
                    board_confidence=round(avg_conf, 3),
                )
            )
        return recommendations


def _mean_board_confidence(board: BoardState) -> float:
    vals = [
        cell.confidence
        for row in board.grid
        for cell in row
        if not cell.is_hole
    ]
    return sum(vals) / len(vals) if vals else 1.0
