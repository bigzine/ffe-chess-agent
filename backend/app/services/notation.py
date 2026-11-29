"""Notation française des coups et nettoyage du texte produit par le LLM.

Les jeunes joueurs français utilisent C (cavalier), F (fou), T (tour), D (dame), R (roi).
Convertir les coups côté serveur, de façon déterministe, évite que le LLM le fasse lui-même :
en « traduisant », il lui arrive d'écrire des caractères cyrilliques ressemblants (« Dе7 »).
"""

import re

_PIECES_FR = {"K": "R", "Q": "D", "R": "T", "B": "F", "N": "C"}
_PIECE_RE = re.compile(r"(?<![A-Za-z])([KQRBN])(?=[a-h1-8x])")
_PROMOTION_RE = re.compile(r"=([QRBN])")

# Caractères cyrilliques / grecs visuellement identiques à des lettres latines utilisées en notation
_HOMOGLYPHS = str.maketrans({
    "а": "a", "е": "e", "о": "o", "с": "c", "р": "p", "х": "x", "у": "y", "к": "k",
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X",
    "ο": "o", "α": "a", "Ο": "O", "Α": "A", "Β": "B", "Ε": "E", "Κ": "K", "Ν": "N", "Τ": "T",
})


def to_french(san_text: str) -> str:
    """'4...Qg5 5.Bxf7+ Kd8 6.O-O' -> '4...Dg5 5.Fxf7+ Rd8 6.O-O' ; 'e8=Q' -> 'e8=D'."""
    text = _PIECE_RE.sub(lambda m: _PIECES_FR[m.group(1)], san_text)
    return _PROMOTION_RE.sub(lambda m: "=" + _PIECES_FR[m.group(1)], text)


def clean_llm_text(text: str) -> str:
    return text.translate(_HOMOGLYPHS)
