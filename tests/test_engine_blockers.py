"""Unit tests for blockers, jelly, chocolate spread, licorice absorption, locks, bombs, ingredients, and holes."""

from engine import (
    BlockerType,
    BoardState,
    CandyColor,
    Move,
    SpecialType,
    is_legal_swap,
    simulate_move,
)


def test_frosting_damaged_by_adjacent_match() -> None:
    board = BoardState.from_ascii(
        """
        B G R O
        R R F2 Y
        O P B G
        """
    )
    # Swap R(0,2) down? No, F2 is at (1,2). Put R at (0,2) matching vertical/horizontal:
    board = BoardState.from_ascii(
        """
        B G R O P
        R R G F2 Y
        O P B G O
        """
    )
    # Wait: R(1,0), R(1,1), R(1,2) is adjacent to F2(1,3)!
    res = simulate_move(board, Move(0, 2, 1, 2))
    assert res.valid
    assert res.blockers_damaged == 1
    assert res.board.cell(1, 3).blocker == BlockerType.FROSTING
    assert res.board.cell(1, 3).blocker_layers == 1


def test_chocolate_cleared_prevents_spread_otherwise_spreads() -> None:
    # Case 1: Match NOT adjacent to chocolate -> chocolate_would_spread is True
    board_far = BoardState.from_ascii(
        """
        B G R O CH
        R R G O P
        O P B G Y
        """
    )
    res_far = simulate_move(board_far, Move(0, 2, 1, 2))
    assert res_far.valid
    assert res_far.chocolate_cleared == 0
    assert res_far.chocolate_would_spread is True

    # Case 2: Match adjacent to chocolate -> cleared, no spread
    board_near = BoardState.from_ascii(
        """
        B G R O P
        R R G CH Y
        O P B G O
        """
    )
    res_near = simulate_move(board_near, Move(0, 2, 1, 2))
    assert res_near.valid
    assert res_near.chocolate_cleared == 1
    assert res_near.chocolate_would_spread is False
    assert res_near.board.cell(1, 3).blocker == BlockerType.NONE


def test_licorice_swirl_absorbs_striped_beam() -> None:
    board = BoardState.from_ascii(
        """
        O G B Y O
        RH RH LS Pj1 Yj1
        B O G P B
        """
    )
    # Swap RH(1,0) and RH(1,1) -> S+S centered at (1,1). Rightward beam hits LS(1,2) and stops!
    res = simulate_move(board, Move(1, 0, 1, 1))
    assert res.valid
    assert res.board.cell(1, 2).blocker == BlockerType.NONE
    # Cells behind LS (1,3 and 1,4) must stay protected!
    assert res.board.cell(1, 3).jelly_layers == 1
    assert res.board.cell(1, 4).jelly_layers == 1


def test_locked_candy_cannot_swap_but_unlocks_on_match() -> None:
    board = BoardState.from_ascii(
        """
        B G R O
        RL R G Y
        O P B G
        """
    )
    # Direct swap involving locked candy is illegal
    assert not is_legal_swap(board, Move(1, 0, 1, 1))
    # Legal swap R(0,2) down to (1,2) matches RL(1,0), R(1,1), R(1,2) -> breaks lock, candy remains!
    res = simulate_move(board, Move(0, 2, 1, 2))
    assert res.valid
    assert res.locks_broken == 1
    assert res.board.cell(1, 0).locked is False
    assert res.board.cell(1, 0).candy_color == CandyColor.RED


def test_bomb_countdown_and_defuse() -> None:
    board = BoardState.from_ascii(
        """
        B G R O
        Rb2 R G Y
        O P B G
        """
    )
    # Defusing bomb at (1,0)
    res_defuse = simulate_move(board, Move(0, 2, 1, 2))
    assert res_defuse.valid
    assert res_defuse.bombs_defused == 1
    assert res_defuse.bomb_exploded is False
    assert res_defuse.min_remaining_bomb_timer is None

    # Ignoring a timer=1 bomb causes explosion
    board_boom = BoardState.from_ascii(
        """
        B G R O Pb1
        R R G O Y
        O P B G O
        """
    )
    res_boom = simulate_move(board_boom, Move(0, 2, 1, 2))
    assert res_boom.valid
    assert res_boom.bombs_defused == 0
    assert res_boom.bomb_exploded is True
    assert res_boom.min_remaining_bomb_timer == 0


def test_ingredient_drops_and_collects_at_bottom_active_row() -> None:
    board = BoardState.from_ascii(
        """
        B G ING O
        O P R   Y
        G B R   R
        Y O G   R
        """
    )
    # Swap R(3,3) left to (3,2) -> clears row? No, make vertical match directly under ING(0,2)
    board = BoardState.from_ascii(
        """
        B G ING O
        O P R   Y
        G P R   O
        Y O B   R
        """
    )
    # Swap R(3,3) left to (3,2) -> vertical R R R directly below ING(0,2)
    res = simulate_move(board, Move(3, 2, 3, 3))
    assert res.valid
    assert res.ingredient_drop_distance == 3
    assert res.ingredients_collected == 1
    assert res.board.cell(3, 2).is_ingredient is False


def test_gravity_falls_through_holes_without_hallucinating() -> None:
    board = BoardState.from_ascii(
        """
        B G O P
        . . R .
        R R G R
        """
    )
    board2 = BoardState.from_ascii(
        """
        G R O P
        . . . .
        B G Y R
        R R G O
        """
    )
    # Match in row 3 col 0..2 via swapping (2,2) Y? Put R at (2,2).
    board2 = BoardState.from_ascii(
        """
        G Y R O
        . . . .
        B G R Y
        R R G O
        """
    )
    res = simulate_move(board2, Move(2, 2, 3, 2))
    assert res.valid
    # R at (0,2) dropped right through hole at (1,2) onto (2,2) above G at (3,2)!
    assert res.board.cell(1, 2).is_hole is True
    assert res.board.cell(2, 2).candy_color == CandyColor.RED
    assert res.board.cell(3, 2).candy_color == CandyColor.GREEN
    assert res.board.cell(0, 0).candy_color == CandyColor.UNKNOWN
    assert res.board.cell(0, 1).candy_color == CandyColor.UNKNOWN
    assert res.board.cell(0, 2).candy_color == CandyColor.UNKNOWN
