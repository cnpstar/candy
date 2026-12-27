"""Unit tests for all Special + Special combos and chained special triggers."""

from engine import (
    BlockerType,
    BoardState,
    CandyColor,
    Move,
    SpecialType,
    is_legal_swap,
    simulate_move,
)


def _filled_board() -> BoardState:
    return BoardState.from_ascii(
        """
        R G B Y O
        G B Y O P
        B Y O P R
        Y O P R G
        O P R G B
        """
    )


def test_striped_plus_striped_clears_row_and_col() -> None:
    board = _filled_board()
    board.grid[2][2].candy_color = CandyColor.RED
    board.grid[2][2].special = SpecialType.STRIPED_H
    board.grid[2][3].candy_color = CandyColor.BLUE
    board.grid[2][3].special = SpecialType.STRIPED_V

    move = Move(2, 2, 2, 3)
    assert is_legal_swap(board, move)
    res = simulate_move(board, move)
    assert res.valid
    assert res.combo_type == "S+S"
    # Row 2 (5 cells) + Col 3 (5 cells) - intersection (1) = 9 cells cleared
    assert res.candies_cleared == 9


def test_striped_plus_wrapped_clears_3_rows_and_3_cols() -> None:
    board = _filled_board()
    board.grid[2][2].special = SpecialType.STRIPED_H
    board.grid[2][3].special = SpecialType.WRAPPED

    res = simulate_move(board, Move(2, 2, 2, 3))
    assert res.valid
    assert res.combo_type == "S+W"
    # On 5x5 centered at (2,3): rows 1,2,3 (15 cells) + cols 2,3,4 (15 cells) - 9 overlap = 21 cells
    assert res.candies_cleared == 21


def test_wrapped_plus_wrapped_double_blasts_5x5() -> None:
    board = _filled_board()
    board.grid[2][2].special = SpecialType.WRAPPED
    board.grid[2][3].special = SpecialType.WRAPPED
    # Put double-layer jelly across 5x5 around (2,3)
    for r in range(5):
        for c in range(1, 5):
            board.grid[r][c].jelly_layers = 2

    res = simulate_move(board, Move(2, 2, 2, 3))
    assert res.valid
    assert res.combo_type == "W+W"
    # Both jelly layers inside the 5x5 radius (cols 1..4) must be completely cleared!
    for r in range(5):
        for c in range(1, 5):
            assert res.board.cell(r, c).jelly_layers == 0
    assert res.jelly_cleared >= 40


def test_color_bomb_plus_normal_clears_all_target_color() -> None:
    board = BoardState.from_ascii(
        """
        R G B Y O
        G R Y O P
        B CB R P G
        Y O P R B
        O P B G R
        """
    )
    # Swap CB(2,1) with R(2,2) -> all 5 Red candies removed
    res = simulate_move(board, Move(2, 1, 2, 2))
    assert res.valid
    assert res.combo_type == "C+N"
    assert res.color_cleared_counts[CandyColor.RED] == 5
    remaining_red = sum(
        1
        for row in res.board.grid
        for cell in row
        if cell.candy_color == CandyColor.RED
    )
    assert remaining_red == 0


def test_color_bomb_plus_striped_fires_beams_for_target_color() -> None:
    board = BoardState.from_ascii(
        """
        O G B Y O
        G R Y O P
        B CB RH P G
        Y O P G B
        O P B G R
        """
    )
    res = simulate_move(board, Move(2, 1, 2, 2))
    assert res.valid
    assert res.combo_type == "C+S"
    # CB + RH + 2 red beams on 5x5 clear 11 distinct cells
    assert res.candies_cleared >= 11


def test_color_bomb_plus_wrapped_double_blasts_each_target_color() -> None:
    board = BoardState.from_ascii(
        """
        O G B Y O
        G R Y O P
        B CB RW P G
        Y O P G B
        O P B G O
        """
    )
    board.grid[1][1].jelly_layers = 2
    res = simulate_move(board, Move(2, 1, 2, 2))
    assert res.valid
    assert res.combo_type == "C+W"
    assert res.board.cell(1, 1).jelly_layers == 0
    assert res.candies_cleared >= 9


def test_color_bomb_plus_color_bomb_clears_entire_board() -> None:
    board = _filled_board()
    board.grid[2][2].candy_color = CandyColor.NONE
    board.grid[2][2].special = SpecialType.COLOR_BOMB
    board.grid[2][3].candy_color = CandyColor.NONE
    board.grid[2][3].special = SpecialType.COLOR_BOMB
    board.grid[0][0].jelly_layers = 1
    board.grid[4][4].blocker = BlockerType.FROSTING
    board.grid[4][4].blocker_layers = 2

    res = simulate_move(board, Move(2, 2, 2, 3))
    assert res.valid
    assert res.combo_type == "C+C"
    assert res.board.cell(0, 0).jelly_layers == 0
    assert res.board.cell(4, 4).blocker == BlockerType.FROSTING
    assert res.board.cell(4, 4).blocker_layers == 1
    assert res.candies_cleared == 24


def test_chained_striped_triggers_orthogonal_striped() -> None:
    board = BoardState.from_ascii(
        """
        G O P B Y
        R R B G O
        O P R RV P
        Y G O B G
        B O Y P O
        """
    )
    # Put horizontal striped at (1,0) that hits nothing vertical? Make vertical match at col 2?
    # Better: swap R(2,2) up to (1,2) with RH at (1,0)? Let's build explicit RH in match.
    board = BoardState.from_ascii(
        """
        G O P B Y
        RH R B RV O
        O P R G P
        Y G O B G
        B O Y P O
        """
    )
    res = simulate_move(board, Move(1, 2, 2, 2))
    assert res.valid
    assert SpecialType.STRIPED_H in res.specials_triggered
    assert SpecialType.STRIPED_V in res.specials_triggered
    # Row 1 and Col 3 both cleared
    assert res.candies_cleared >= 9


def test_jelly_fish_combo_targets_highest_priority_jelly() -> None:
    board = _filled_board()
    board.grid[2][2].special = SpecialType.JELLY_FISH
    board.grid[2][3].special = SpecialType.STRIPED_H
    board.grid[0][4].jelly_layers = 2

    res = simulate_move(board, Move(2, 2, 2, 3))
    assert res.valid
    assert res.combo_type == "F+S"
    assert res.board.cell(0, 4).jelly_layers == 1
    assert res.candies_cleared >= 8
