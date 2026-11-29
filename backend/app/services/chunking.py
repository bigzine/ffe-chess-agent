"""Découpage (chunking) des articles Wikichess avant vectorisation.

Stratégie :
- découpage par phrases, regroupées jusqu'à `max_chars` caractères (~150 tokens) ;
- chevauchement d'une phrase entre deux chunks consécutifs pour ne pas couper une idée ;
- chaque chunk reçoit un **en-tête de contexte** (famille d'ouverture, nom, code ECO, ligne de
  coups). Cet en-tête est vectorisé avec le texte : un passage comme « The main move. Black
  doesn't fear… » n'a de sens qu'associé à « Partie espagnole, 1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 ».
"""

import re
from dataclasses import dataclass, field

# Fin de phrase : ". ", "! ", "? " suivis d'une majuscule, d'un guillemet ou d'un nombre.
# Un nombre suivi d'un point est un numéro de coup ("dxc6! 4.Nxe5") : on ne coupe pas.
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"“(]|\d+\b(?!\.))")


@dataclass
class Chunk:
    id: str
    article_id: str
    chunk_index: int
    text: str  # texte brut du passage (affiché à l'utilisateur)
    embedding_text: str  # en-tête de contexte + texte (vectorisé)
    metadata: dict = field(default_factory=dict)


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_END.split(text.strip()) if s.strip()]


def chunk_text(text: str, max_chars: int = 600, overlap_sentences: int = 1) -> list[str]:
    sentences = split_sentences(text)
    chunks: list[str] = []
    current: list[str] = []

    for sentence in sentences:
        # Phrase trop longue à elle seule : on la coupe sur les mots
        if len(sentence) > max_chars:
            if current:
                chunks.append(" ".join(current))
                current = []
            chunks.extend(_split_long(sentence, max_chars))
            continue

        candidate_len = len(" ".join([*current, sentence]))
        if current and candidate_len > max_chars:
            chunks.append(" ".join(current))
            current = current[-overlap_sentences:] if overlap_sentences else []
            # si le chevauchement + la phrase dépasse encore, on repart de zéro
            if len(" ".join([*current, sentence])) > max_chars:
                current = []
        current.append(sentence)

    if current:
        tail = " ".join(current)
        if not chunks or tail not in chunks[-1]:
            chunks.append(tail)
    return chunks


def _split_long(sentence: str, max_chars: int) -> list[str]:
    words, parts, current = sentence.split(), [], ""
    for word in words:
        if current and len(current) + 1 + len(word) > max_chars:
            parts.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    if current:
        parts.append(current)
    return parts


def context_header(article: dict) -> str:
    name = article.get("wikichess_opening")
    eco = article.get("eco")
    title = f"{article['family']} ({article['family_en']})"
    details = " — ".join(x for x in [name, f"ECO {eco}" if eco else None] if x)
    header = f"Ouverture : {title}" + (f" — {details}" if details else "")
    if article.get("variation_fr"):
        header += f"\nVariante : {article['variation_fr']}"
    return header + f"\nCoups : {article['line_pgn']}"


def chunk_article(article: dict, max_chars: int = 600, overlap_sentences: int = 1) -> list[Chunk]:
    header = context_header(article)
    metadata = {
        "family": article["family"],
        "family_en": article["family_en"],
        "opening": article.get("wikichess_opening") or article["family_en"],
        "variation": article.get("variation_fr") or "",
        "eco": article.get("eco") or "",
        "line_pgn": article["line_pgn"],
        "fen": article["fen"],
        "url": article["url"],
        "source": "wikichess",
    }
    return [
        Chunk(
            id=f"{article['id']}#{i}",
            article_id=article["id"],
            chunk_index=i,
            text=part,
            embedding_text=f"{header}\n\n{part}",
            metadata=metadata,
        )
        for i, part in enumerate(chunk_text(article["text"], max_chars, overlap_sentences))
    ]
