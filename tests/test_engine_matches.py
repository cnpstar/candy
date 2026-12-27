"""Unit tests for match detection, special creation rules, and legal moves."""

from engine import (
    BoardState,
    CandyColor,
    Move,
    SpecialType,
    find_match_groups,
    generate_legal_moves,
    is_legal_swap,
    simulate_move,
)


def test_simple_match_3_clears_and_fills_unknown() -> None:
    board = BoardState.from_ascii(
        """
        B G Y O P
        R R G R Y
        O P B G O
        Y O P B G
        """
    )
    move = Move(1, 2, 1, 3)  # G at (1,2) <-> R at (1,3) doesn't match; swap (0,2)? No:
    # Make vertical match swap: move R at (1,3) left? No: (1,0) R, (1,1) R, (1,2) G, (1,3) R
    board = BoardState.from_ascii(
        """
        B G R O P
        R R G Y O
        O P B G Y
        Y O P B G
        """
    )
    move = Move(0, 2, 1, 2)  # swap R(0,2) down into (1,2) -> R R R
    assert is_legal_swap(board, move)
    res = simulate_move(board, move)
    assert res.valid
    assert res.candies_cleared == 3
    assert res.specials_created == []
    assert res.color_cleared_counts[CandyColor.RED] == 3
    # No hallucinated random colors: top cells above cleared slots become UNKNOWN
    assert res.board.cell(0, 0).candy_color == CandyColor.UNKNOWN
    assert res.board.cell(0, 1).candy_color == CandyColor.UNKNOWN
    assert res.board.cell(0, 2).candy_color == CandyColor.UNKNOWN
    # Existing candies dropped properly
    assert res.board.cell(1, 0).candy_color == CandyColor.BLUE
    assert res.board.cell(1, 1).candy_color == CandyColor.GREEN
    assert res.board.cell(1, 2).candy_color == CandyColor.GREEN


def test_match_4_striped_orientation_follows_swap_axis() -> None:
    # Vertical swap creating horizontal 4-in-a-row -> STRIPED_V
    board_v = BoardState.from_ascii(
        """
        B G R O P
        R R G R Y
        O P B G O
        Y O P B G
        """
    )
    # Wait: (1,2) is G, (0,2) is R -> swapping vertically makes R R R R
    res_v = simulate_move(board_v, Move(0, 2, 1, 2))
    assert res_v.valid
    assert res_v.specials_created == [SpecialType.STRIPED_V]
    assert res_v.board.cell(1, 2).special == SpecialType.STRIPED_V
    assert res_v.board.cell(1, 2).candy_color == CandyColor.RED

    # Horizontal swap creating vertical 4-in-a-column -> STRIPED_H
    board_h = BoardState.from_ascii(
        """
        B R O P Y
        G R B O P
        O G R Y B
        P R Y G O
        Y O P B G
        """
    )
    res_h = simulate_move(board_h, Move(2, 1, 2, 2))
    assert res_h.valid
    assert res_h.specials_created == [SpecialType.STRIPED_H]
    # After gravity, the newly formed STRIPED_H drops from (2,1) to (3,1)
    assert res_h.board.cell(3, 1).special == SpecialType.STRIPED_H


def test_match_t_and_l_create_wrapped() -> None:
    # L-shape match on Red: (1,1), (1,2), (1,3) and (1,1), (2,1), (3,1)
    board = BoardState.from_ascii(
        """
        B R G O P
        O G R R Y
        P R B G O
        Y R O P G
        G O P Y B
        """
    )
    move = Move(0, 1, 1, 1)  # swap R(0,1) down to (1,1)
    res = simulate_move(board, move)
    assert res.valid
    assert res.specials_created == [SpecialType.WRAPPED]
    assert res.candies_cleared >= 5
    wrapped_cells = [
        res.board.cell(r, c)
        for r in range(res.board.rows)
        for c in range(res.board.cols)
        if res.board.cell(r, c).special == SpecialType.WRAPPED
    ]
    assert len(wrapped_cells) == 1
    assert wrapped_cells[0].candy_color == CandyColor.RED


def test_match_5_in_line_creates_color_bomb() -> None:
    board = BoardState.from_ascii(
        """
        B G R O P
        R R G R R
        O P B G O
        Y O P B G
        """
    )
    move = Move(0, 2, 1, 2)
    res = simulate_move(board, move)
    assert res.valid
    assert res.specials_created == [SpecialType.COLOR_BOMB]
    assert res.board.cell(1, 2).special == SpecialType.COLOR_BOMB
    assert res.board.cell(1, 2).candy_color == CandyColor.NONE


def test_simultaneous_multiple_matches_both_clear() -> None:
    # Single swap creates a horizontal Red 3-match AND a horizontal Blue 3-match
    board = BoardState.from_ascii(
        """
        O P G Y O
        R R B G Y
        B B R O P
        Y O P G B
        """
    )
    move = Move(1, 2, 2, 2)
    res = simulate_move(board, move)
    assert res.valid
    assert res.candies_cleared == 6
    assert res.color_cleared_counts[CandyColor.RED] == 3
    assert res.color_cleared_counts[CandyColor.BLUE] == 3


def test_unknown_cells_never_match() -> None:
    board = BoardState.from_ascii(
        """
        ? ? ?
        R G B
        """
    )
    assert find_match_groups(board) == []
    assert generate_legal_moves(board) == []


def test_generate_legal_moves_preserves_horizontal_and_vertical_from_same_cell() -> None:
    # Cell (0,0) can legally swap right AND down (no elif bug!)
    board = BoardState.from_ascii(
        """
        G R O P
        R B Y G
        O G B Y
        P B G O
        """
    )
    # Use a clearer setup where (1,1) swaps right AND down legally
    board2 = BoardState.from_ascii(
        """
        Y R O P Y
        G R B G O
        R O R Y B
        P G B O Y
        O B Y P G
        """
    )
    # Actually place two adjacent specials so (1,1) can swap right AND down legally
    board3 = BoardState.from_ascii(
        """
        O P G Y
        B RH RV O
        G RW P B
        Y O B G
        """
    )
    moves = generate_legal_moves(board3)
    assert Move(1, 1, 1, 2) in moves
    assert Move(1, 1, 2, 1) in moves
