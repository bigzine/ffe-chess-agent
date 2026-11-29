import pytest

from app.services.errors import InvalidFenError
from app.services.fen import parse_fen
from tests.conftest import AFTER_E4_FEN, START_FEN


def test_parse_valid_fen():
    assert parse_fen(START_FEN).fen() == START_FEN


def test_underscores_are_accepted_as_spaces():
    assert parse_fen(AFTER_E4_FEN.replace(" ", "_")).fen() == AFTER_E4_FEN


@pytest.mark.parametrize(
    "fen",
    [
        "",
        "pas-une-fen",
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP w KQkq - 0 1",  # 7 rangées
        "8/8/8/8/8/8/8/8 w - - 0 1",  # aucun roi
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR x KQkq - 0 1",  # trait invalide
    ],
)
def test_invalid_fen_raises(fen):
    with pytest.raises(InvalidFenError):
        parse_fen(fen)
