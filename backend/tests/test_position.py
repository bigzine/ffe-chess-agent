import pytest

from app.services.errors import InvalidFenError
from app.services.position import board_from_moves, describe_position, move_history_pgn


def test_board_from_mixed_uci_and_san_moves():
    board = board_from_moves(["e2e4", "c5", "Nf3", "d7d6"])
    assert move_history_pgn(board) == "1. e4 c5 2. Nf3 d6"
    assert board.fen() == "rnbqkbnr/pp2pppp/3p4/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 3"


def test_illegal_move_is_rejected_with_its_index():
    with pytest.raises(InvalidFenError, match="n°2"):
        board_from_moves(["e4", "e4"])


def test_description_contains_all_views_of_the_position():
    board = board_from_moves(["e4", "e5", "Nf3", "Nc6", "Bb5"])
    text = describe_position(board)
    assert "FEN : r1bqkbnr/pppp1ppp/2n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 3 3" in text
    assert "Trait : Noirs" in text
    assert "1. e4 e5 2. Nf3 Nc6 3. Bb5" in text
    assert "a6" in text and "Nf6" in text  # coups légaux
    assert "égalité matérielle" in text
    # Échiquier vu des Noirs : la 1re rangée affichée est la 1re rangée (rangée des Blancs)
    assert text.splitlines()[4].startswith("1 |")


def test_check_is_reported():
    board = board_from_moves(["e4", "f5", "Qh5+"])
    assert "en échec" in describe_position(board)
