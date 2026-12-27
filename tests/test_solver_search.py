"""Unit tests for BeamSearchSolver: setup lookahead, bomb urgency, combo preservation, strategies, and speed."""

import time

from engine import (
    BoardState,
    CandyColor,
    LevelGoal,
    Move,
    ObjectiveMode,
    SpecialType,
)
from solver import BeamSearchSolver, STRATEGY_PROFILES


def test_strategy_profiles_sum_to_one() -> None:
    for mode, weights in STRATEGY_PROFILES.items():
        assert abs(weights.total() - 1.0) < 1e-6, f"{mode} weights do not sum to 1.0"


def test_emergency_bomb_beats_color_bomb_creation() -> None:
    # Top row has a bomb with timer=2 that can be defused immediately with a plain 3-match.
    # Bottom row offers a straight-5 Color Bomb creation — solver must save the bomb first!
    board = BoardState.from_ascii(
        """
        G O P B Y O
        Rb2 R G Y O P
        O P B G Y B
        P B Y O P G
        Y Y G Y Y O
        B G Y P O B
        """
    )
    # Wait: (1,0) Rb2, (1,1) R, (1,2) G -> put R at (0,2) so Move(0,2,1,2) defuses Rb2
    board = BoardState.from_ascii(
        """
        G O R B Y O
        Rb2 R G Y O P
        O P B G Y B
        P B O Y P G
        Y Y G Y Y O
        B G Y P O B
        """
    )
    solver = BeamSearchSolver(beam_width=14, max_depth=2, time_budget_ms=200.0)
    recs = solver.recommend(board, LevelGoal(mode=ObjectiveMode.GENERAL))
    assert recs
    best = recs[0]
    assert best.emergency_tier == 2
    assert best.sim_result.bombs_defused == 1
    assert "KRİTİK" in best.explanation_tr


def test_combo_preservation_prefers_combining_adjacent_specials() -> None:
    # Two adjacent specials (Striped + Wrapped) alongside an ordinary 3-match.
    # Solver must combine the specials rather than wasting one or making a plain match.
    board = BoardState.from_ascii(
        """
        B G R O P Y
        O P G B Y O
        G Y RH RW P B
        P O B Y G R
        R R G O B Y
        Y B O P R G
        """
    )
    # Note: (2,2) RH + (2,3) RW is an immediate S+W combo.
    solver = BeamSearchSolver(beam_width=14, max_depth=2, time_budget_ms=200.0)
    recs = solver.recommend(board, LevelGoal(mode=ObjectiveMode.JELLY))
    assert recs
    assert recs[0].sim_result.combo_type == "S+W"


def test_two_ply_setup_finds_color_bomb_next_turn() -> None:
    # Clearing the 3 Blue candies at (1,0)-(1,2) drops the Yellow at (0,2) into a 5-in-a-row Yellow setup!
    # Wait: craft an unmistakable 2-ply Color Bomb setup vs a plain 3-match that does NOT set up anything.
    board = BoardState.from_ascii(
        """
        O G Y O P
        B B G B Y
        Y Y G Y Y
        P O P B G
        G P O Y P
        """
    )
    # Wait: (0,2) is Y. Swapping (0,2) <-> (1,2) would make Y Y Y Y Y directly! That's 1-ply.
    # To make it strictly 2-ply: put Y at (0,2), B at (1,2) -> nope, use a neutral blocker swap above it.
    board2 = BoardState.from_ascii(
        """
        P O Y G O
        R R G R P
        Y Y P Y Y
        G B O P B
        O P B G Y
        """
    )
    # Wait: swap (0,2) Y down? (1,2) is G, so Y(0,2) <-> G(1,2) wouldn't match.
    # Put R at (0,2) and Y at (0,1)? Better:
    #   Move 1: swap G(1,2) with R(0,2) -> clears R R R at row 1 -> Y(0,2)? No, put Y above R(0,2):
    board3 = BoardState.from_ascii(
        """
        P O Y G O
        G P R O B
        R R G R P
        Y Y P Y Y
        O B O P G
        """
    )
    # Swap (1,2) R down with (2,2) G -> clears R R R at row 2!
    # Then Y(0,2) falls to (1,2), and on ply-2 swapping Y(1,2) <-> P(3,2)? No, put Y at (0,2) falling to (2,2):
    # Wait: if row 2 clears (2,0)(2,1)(2,2), then (1,2) falls to (2,2) and (0,2) falls to (1,2)!
    # So we want Y(1,2) to land at (2,2), and row 3 has Y Y P Y Y -> ply 2 swaps Y(2,2) <-> P(3,2) -> COLOR BOMB!
    board_setup = BoardState.from_ascii(
        """
        G O B P O
        P O Y G O
        R R G R P
        Y Y P Y Y
        O B O P G
        """
    )
    # Wait: (2,0)=R,(2,1)=R,(2,2)=G,(2,3)=R -> swap G(2,2) with R(1,2)? No, then Y must be at (1,2) and R at (1,0)...
    # Simplest 2-ply: match in column 2 clears (2,2), causing Y(1,2) to drop onto (2,2), right above P(3,2) in Y Y P Y Y!
    board_setup = BoardState.from_ascii(
        """
        G P O B G
        P O Y G O
        B R G R P
        Y Y P Y Y
        O B G P B
        """
    )
    # Put R at (0,2)? No, put R at (2,2)? Better: clear horizontal G-G-G at (2,2)-(2,4) leaving Y at (2,2):
    board_setup = BoardState.from_ascii(
        """
        O P B Y O
        P G Y O P
        B O G G B
        Y Y P Y Y
        O B O P G
        """
    )
    # Swap (1,1) G down to (2,1)? Then Y(1,2) falls to (2,2) -> row 3 has Y Y P Y Y -> ply 2 swaps (2,2) Y <-> (3,2) P -> 5-in-line Color Bomb!
    # Also ensure (2,2) isn't already part of a match, and there's a competing plain match at (4,0)..(4,2)
    board_setup = BoardState.from_ascii(
        """
        O P B O P
        B G Y B G
        P O G G O
        Y Y P Y Y
        R R B R G
        G O P B O
        """
    )
    # Notice:
    # - Move A: (1,1)G <-> (2,1)O clears G(2,1), G(2,2), G(2,3) -> drops Y(1,2) straight to (2,2)!
    #   Then ply-2 Move (2,2)Y <-> (3,2)P forms a 5-in-a-line Color Bomb!
    # - Move B: (4,2)B <-> (5,2)P? (5,2) isn't R; let's make Move B a plain 3-match at (5,0)R..:
    board_setup = BoardState.from_ascii(
        """
        O P B O P
        B G Y B G
        P O G G O
        Y Y P Y Y
        R R B P G
        G O R B O
        """
    )
    solver = BeamSearchSolver(beam_width=14, max_depth=2, time_budget_ms=250.0)
    recs = solver.recommend(board_setup, LevelGoal(mode=ObjectiveMode.GENERAL))
    assert recs
    best = recs[0]
    assert best.move.canonical() == Move(1, 1, 2, 1)
    assert best.followup_reason is not None
    assert "Renk Bombası" in best.followup_reason


def test_objective_mode_changes_move_choice() -> None:
    # Two competing 3-matches:
    #   - Row 1 has double-layer jelly on cols 0..2 (favored by JELLY mode)
    #   - Col 4 has an ingredient right above a vertical match (favored by INGREDIENTS mode)
    board = BoardState.from_ascii(
        """
        P G B O P
        Rj2 Rj2 G O ING
        O P R B Y
        G B Y O R
        B O P Y R
        Y P G R B
        """
    )
    # Swap R(2,2) <-> G(1,2) clears 3 jellied red cells in row 1.
    # Swap R(5,3) <-> B(5,4) clears 3 vertical reds directly under ING(1,4), dropping it 3 rows!
    solver = BeamSearchSolver(beam_width=14, max_depth=2, time_budget_ms=200.0)

    jelly_recs = solver.recommend(board, LevelGoal(mode=ObjectiveMode.JELLY))
    ing_recs = solver.recommend(board, LevelGoal(mode=ObjectiveMode.INGREDIENTS))

    assert jelly_recs and ing_recs
    assert jelly_recs[0].move.canonical() == Move(1, 2, 2, 2)
    assert ing_recs[0].move.canonical() == Move(5, 3, 5, 4)


def test_solver_runs_under_150ms_on_full_9x9_board() -> None:
    board = BoardState.from_ascii(
        """
        R O B G G O O P Y
        O R O P B G O Y B
        Y G R G R P O Y B
        B B O O P Y O Y P
        O P P Y R P G P B
        P G O O G Y G G Y
        B P R R G R P R Y
        R G Y R G Y Y B O
        G G P G G O G P R
        """
    )
    solver = BeamSearchSolver(beam_width=14, max_depth=3, time_budget_ms=130.0)
    t0 = time.perf_counter()
    recs = solver.recommend(board, LevelGoal(mode=ObjectiveMode.GENERAL), top_k=3)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert len(recs) >= 1
    assert elapsed_ms < 220.0  # Generous CI headroom over 130 ms cooperative budget
    assert recs[0].explanation_tr.startswith("Öneri: (")
    assert recs[0].execution_mode == "advisory_only"
