"""Faits géométriques calculés par python-chess, donnés au LLM pour qu'il n'ait rien à deviner.

Un LLM qui explique un coup de mémoire se trompe souvent sur l'échiquier : « 2...Cc6 attaque e4 »,
« 3.Cd2 ne bloque pas le fou c1 ». On calcule donc, pour chaque coup candidat, ce que la pièce
attaque, défend et contrôle, et les lignes que le coup ouvre ou ferme. Le coach n'a plus qu'à
expliquer l'idée.
"""

import chess

from app.services.position import PIECE_VALUES

_NAMES = {chess.PAWN: "pion", chess.KNIGHT: "cavalier", chess.BISHOP: "fou", chess.ROOK: "tour",
          chess.QUEEN: "dame", chess.KING: "roi"}
_FEMININE = {chess.ROOK, chess.QUEEN}
_SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)
# Centre élargi (c3-f6) : seules les défenses utiles à l'explication d'une ouverture sont citées
_CENTRE = chess.SquareSet(chess.BB_FILES[2] | chess.BB_FILES[3] | chess.BB_FILES[4] | chess.BB_FILES[5]) \
    & chess.SquareSet(chess.BB_RANKS[2] | chess.BB_RANKS[3] | chess.BB_RANKS[4] | chess.BB_RANKS[5])
_LIGHT_SQUARE_BISHOP = {True: "de cases blanches", False: "de cases noires"}


def describe_move(board: chess.Board, move: chess.Move) -> str:
    """Faits vérifiés sur un coup légal, en une ligne (« pion d7 → d6 ; contrôle c5 ; … »)."""
    us, them = board.turn, not board.turn
    after = board.copy(stack=False)
    after.push(move)
    origin, target = move.from_square, move.to_square
    piece = board.piece_at(origin)

    facts = [f"{_NAMES[piece.piece_type]} {chess.square_name(origin)} → {chess.square_name(target)}"]
    if board.is_castling(move):
        rook = next(s for s in after.pieces(chess.ROOK, us) if not board.pieces(chess.ROOK, us) & chess.BB_SQUARES[s])
        facts = [f"roque : roi en {chess.square_name(target)}, tour en {chess.square_name(rook)}"]
    if move.promotion:
        facts.append(f"promotion en {_NAMES[move.promotion]}")
    if board.is_capture(move):
        taken = board.piece_at(target)
        facts.append(f"prend {_piece(board, target)}" if taken else "prend un pion en passant")
    if after.is_checkmate():
        return " ; ".join([*facts, "échec et mat"])
    if after.is_check():
        facts.append("fait échec")

    reach = after.attacks(target)
    _add(facts, "attaque", [_with_defence(after, s) for s in reach & after.occupied_co[them]
                            if after.piece_type_at(s) != chess.KING])
    _add(facts, "défend", [_piece(after, s) for s in reach & after.occupied_co[us]
                           if after.piece_type_at(s) != chess.KING
                           and (s in _CENTRE or after.attackers(them, s))])
    _add(facts, "contrôle les cases vides", [chess.square_name(s) for s in reach & ~after.occupied], sep=" ")

    for square in _sliders(after, us):
        # La tour qui vient de roquer n'était pas là avant : rien à comparer
        if square == target or board.piece_at(square) != after.piece_at(square):
            continue
        # La case d'arrivée est occupée par notre propre pièce : ce n'est pas une ligne ouverte
        gained = after.attacks(square) & ~board.attacks(square) & ~chess.SquareSet.from_square(target)
        lost = board.attacks(square) & ~after.attacks(square)
        if len(gained) > 1:  # une seule case gagnée (tour a8 → b8) n'explique rien
            hit = [_piece(after, s) for s in gained & after.occupied_co[them] if after.piece_type_at(s) != chess.KING]
            facts.append(f"ouvre la ligne {_of(after, square)} ({_squares(gained)})"
                         + (f", qui attaque maintenant {', '.join(hit)}" if hit else ""))
        if lost:
            facts.append(f"bloque la ligne {_of(after, square)} (plus d'accès à {_squares(lost)})")
    for square in _sliders(after, them):
        if lost := board.attacks(square) & ~after.attacks(square):
            facts.append(f"coupe la ligne {_of(after, square)} adverse (plus d'accès à {_squares(lost)})")

    attackers = after.attackers(them, target)
    if attackers:
        defenders = after.attackers(us, target)
        facts.append(f"en {chess.square_name(target)}, peut être pris par {_list(after, attackers)}, "
                     + (f"défendu par {_list(after, defenders)}" if defenders else "non défendu"))
    return " ; ".join(facts)


def describe_san(board: chess.Board, san: str) -> str:
    return describe_move(board, board.parse_san(san))


def describe_tension(board: chess.Board) -> list[str]:
    """Pièces attaquées et clouages de la position, pour les deux camps."""
    facts = []
    for color, label in ((chess.WHITE, "blanches"), (chess.BLACK, "noires")):
        hit = []
        for square in chess.SquareSet(board.occupied_co[color]):
            attackers = board.attackers(not color, square)
            if attackers and board.piece_type_at(square) != chess.KING:
                defenders = board.attackers(color, square)
                hit.append(f"{_piece(board, square)} (par {_list(board, attackers)} ; "
                           + (f"défendu par {_list(board, defenders)})" if defenders else "non défendu)"))
        facts.append(f"Pièces {label} attaquées : {', '.join(hit) or 'aucune'}")
    pins = [p for color in chess.COLORS for p in _pins(board, color)]
    facts.append(f"Clouages : {' ; '.join(pins) or 'aucun'}")
    return facts


def _pins(board: chess.Board, color: chess.Color) -> list[str]:
    """Pièces de `color` clouées sur leur roi, leur dame ou une tour (de plus grande valeur qu'elles)."""
    pins = []
    for slider in _sliders(board, not color):
        for square in board.attacks(slider) & board.occupied_co[color]:
            front = board.piece_type_at(square)
            # On retire la pièce : qu'y a-t-il derrière, sur la même ligne ?
            without = board.copy(stack=False)
            without.remove_piece_at(square)
            behind = without.attacks(slider) & ~board.attacks(slider) & board.occupied_co[color]
            for target in behind:
                kind = board.piece_type_at(target)
                if front != chess.KING and (
                        kind == chess.KING or PIECE_VALUES[kind] > max(PIECE_VALUES[front], 3)):
                    pins.append(f"{_piece(board, square)} cloué sur {_piece(board, target)} "
                                f"par {_piece(board, slider)}")
    return pins


def _sliders(board: chess.Board, color: chess.Color) -> list[chess.Square]:
    return [s for kind in _SLIDERS for s in board.pieces(kind, color)]


def _piece(board: chess.Board, square: chess.Square) -> str:
    piece = board.piece_at(square)
    feminine = piece.piece_type in _FEMININE
    color = ("blanche" if feminine else "blanc") if piece.color else ("noire" if feminine else "noir")
    return f"{_NAMES[piece.piece_type]} {color} {chess.square_name(square)}"


def _of(board: chess.Board, square: chess.Square) -> str:
    kind = board.piece_type_at(square)
    text = f"{'de la' if kind in _FEMININE else 'du'} {_NAMES[kind]} {chess.square_name(square)}"
    if kind == chess.BISHOP:
        text += f" {_LIGHT_SQUARE_BISHOP[bool(chess.BB_SQUARES[square] & chess.BB_LIGHT_SQUARES)]}"
    return text


def _with_defence(board: chess.Board, square: chess.Square) -> str:
    defenders = board.attackers(board.color_at(square), square)
    return _piece(board, square) + (f" (défendu par {_list(board, defenders)})" if defenders else " (non défendu)")


def _list(board: chess.Board, squares: chess.SquareSet) -> str:
    return ", ".join(_piece(board, s) for s in squares)


def _squares(squares: chess.SquareSet) -> str:
    return " ".join(chess.square_name(s) for s in squares)


def _add(facts: list[str], label: str, items: list[str], sep: str = ", ") -> None:
    if items:
        facts.append(f"{label} {sep.join(items)}")
