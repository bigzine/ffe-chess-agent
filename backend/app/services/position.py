"""Représentation textuelle d'une position pour le LLM.

Inspirée de la Kaggle Game Arena (affrontement de LLM aux échecs) : un LLM « voit » mal une FEN
brute. On lui transmet donc plusieurs vues redondantes de la même position :
- la FEN (identifiant exact) ;
- un échiquier ASCII orienté, avec coordonnées ;
- l'historique des coups en notation algébrique (PGN), quand il est connu ;
- la liste exhaustive des coups légaux en SAN, pour qu'il ne propose jamais un coup impossible ;
- des faits calculés (échec, roque possible, matériel) qu'il n'a pas à déduire lui-même.
"""

import chess

from app.services.errors import InvalidFenError

_PIECE_VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
_PIECE_NAMES_FR = {chess.PAWN: "pions", chess.KNIGHT: "cavaliers", chess.BISHOP: "fous",
                   chess.ROOK: "tours", chess.QUEEN: "dames"}


def board_from_moves(moves: list[str]) -> chess.Board:
    """Rejoue une liste de coups (UCI « e2e4 » ou SAN « e4 ») depuis la position initiale."""
    board = chess.Board()
    for i, raw in enumerate(moves, start=1):
        try:
            move = chess.Move.from_uci(raw) if _looks_like_uci(raw) else board.parse_san(raw)
        except ValueError as exc:
            raise InvalidFenError(f"Coup n°{i} invalide : '{raw}'") from exc
        if move not in board.legal_moves:
            raise InvalidFenError(f"Coup n°{i} illégal dans la position : '{raw}'")
        board.push(move)
    return board


def _looks_like_uci(raw: str) -> bool:
    return len(raw) in (4, 5) and raw[0] in "abcdefgh" and raw[1].isdigit() and raw[2] in "abcdefgh"


def move_history_pgn(board: chess.Board) -> str:
    """Historique des coups joués (board doit avoir été construit coup par coup)."""
    if not board.move_stack:
        return ""
    return board.root().variation_san(board.move_stack)


def ascii_board(board: chess.Board) -> str:
    """Échiquier vu du côté du joueur au trait (comme sur un vrai échiquier)."""
    ranks = range(7, -1, -1) if board.turn == chess.WHITE else range(8)
    files = range(8) if board.turn == chess.WHITE else range(7, -1, -1)
    lines = []
    for rank in ranks:
        row = []
        for file in files:
            piece = board.piece_at(chess.square(file, rank))
            row.append(piece.symbol() if piece else ".")
        lines.append(f"{rank + 1} | {' '.join(row)}")
    lines.append("    " + " ".join(chess.FILE_NAMES[f] for f in files))
    return "\n".join(lines)


def material_balance(board: chess.Board) -> int:
    """Différence de matériel en points (positif = avantage blanc)."""
    return sum(
        _PIECE_VALUES[pt] * (len(board.pieces(pt, chess.WHITE)) - len(board.pieces(pt, chess.BLACK)))
        for pt in _PIECE_VALUES
    )


def describe_balance(diff: int) -> str:
    if diff == 0:
        return "égalité matérielle"
    return f"{'Blancs' if diff > 0 else 'Noirs'} +{abs(diff)}"


def material_summary(board: chess.Board) -> str:
    parts, totals = [], {}
    for color, label in ((chess.WHITE, "Blancs"), (chess.BLACK, "Noirs")):
        counts = {pt: len(board.pieces(pt, color)) for pt in _PIECE_VALUES}
        totals[color] = sum(_PIECE_VALUES[pt] * n for pt, n in counts.items())
        detail = ", ".join(f"{n} {_PIECE_NAMES_FR[pt]}" for pt, n in counts.items() if n)
        parts.append(f"{label} : {detail} (= {totals[color]} points)")
    return "; ".join(parts) + f" → {describe_balance(totals[chess.WHITE] - totals[chess.BLACK])}"


_PIECE_LETTERS_FR = {chess.KING: "R", chess.QUEEN: "D", chess.ROOK: "T", chess.BISHOP: "F", chess.KNIGHT: "C",
                     chess.PAWN: ""}


def piece_list(board: chess.Board, color: chess.Color) -> str:
    """Liste explicite des pièces et de leurs cases, en notation française (« Rg1, Dd1, Cf3, pions a2 b2… »).

    Un LLM lit bien mieux une liste de cases qu'un échiquier ASCII : c'est la vue qui limite le plus
    les erreurs du type « le pion e5 » alors qu'il a été échangé.
    """
    pieces = []
    for pt in (chess.KING, chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT):
        pieces += [f"{_PIECE_LETTERS_FR[pt]}{name}" for name in sorted(map(chess.square_name, board.pieces(pt, color)))]
    pawns = sorted(map(chess.square_name, board.pieces(chess.PAWN, color)))
    return ", ".join(pieces) + (f" ; pions : {' '.join(pawns)}" if pawns else " ; aucun pion")


def describe_position(board: chess.Board) -> str:
    side = "Blancs" if board.turn == chess.WHITE else "Noirs"
    legal = sorted(board.san(m) for m in board.legal_moves)
    facts = []
    if board.is_check():
        facts.append(f"les {side} sont en échec")
    castling = [label for flag, label in (
        (board.has_kingside_castling_rights(board.turn), "petit roque (O-O)"),
        (board.has_queenside_castling_rights(board.turn), "grand roque (O-O-O)"),
    ) if flag]
    facts.append("droits de roque : " + (", ".join(castling) if castling else "aucun"))
    history = move_history_pgn(board)

    lines = [
        f"FEN : {board.fen()}",
        f"Trait : {side} (coup n°{board.fullmove_number})",
        f"Coups joués : {history or 'inconnus (position fournie par FEN)'}",
        "Échiquier (majuscules = Blancs, minuscules = Noirs, vu du côté du joueur au trait) :",
        ascii_board(board),
        f"Pièces blanches : {piece_list(board, chess.WHITE)}",
        f"Pièces noires : {piece_list(board, chess.BLACK)}",
        f"Matériel : {material_summary(board)}",
        f"Faits : {'; '.join(facts)}",
        f"Coups légaux ({len(legal)}) : {' '.join(legal)}",
    ]
    return "\n".join(lines)
