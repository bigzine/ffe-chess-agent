"""Validation et normalisation des positions FEN avec python-chess."""

import chess

from app.services.errors import InvalidFenError


def normalize_fen_input(raw: str) -> str:
    """Accepte les FEN dont les espaces ont été remplacés par '_' (pratique dans une URL).

    Le caractère '_' n'existe pas dans l'alphabet FEN, le remplacement est donc sans ambiguïté.
    """
    return " ".join(raw.replace("_", " ").split())


def parse_fen(raw: str) -> chess.Board:
    """Construit un échiquier à partir d'une FEN et vérifie que la position est légale."""
    fen = normalize_fen_input(raw)
    if not fen:
        raise InvalidFenError("FEN vide.")
    try:
        board = chess.Board(fen)
    except ValueError as exc:
        raise InvalidFenError(f"FEN invalide : {exc}") from exc

    status = board.status()
    if status != chess.STATUS_VALID:
        raise InvalidFenError(f"Position illégale : {_describe_status(status)}")
    return board


def side_to_move(board: chess.Board) -> str:
    return "white" if board.turn == chess.WHITE else "black"


def _describe_status(status: chess.Status) -> str:
    reasons = [
        flag.name.lower()
        for flag in chess.Status
        if flag and flag != chess.STATUS_VALID and status & flag
    ]
    return ", ".join(reasons) or "inconnue"
