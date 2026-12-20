"""Interprétation des noms d'ouvertures (Lichess ou saisis par l'élève) pour la recherche de vidéos.

« Sicilian Defense: Najdorf Variation, English Attack » → famille « Sicilian Defense », variante
« Najdorf Variation ». Les noms français sont reconnus aussi (« défense sicilienne Najdorf »).
"""

import re
import unicodedata
from dataclasses import dataclass

# (nom Lichess, nom français, autres appellations)
_CATALOG: list[tuple[str, str, tuple[str, ...]]] = [
    ("Italian Game", "partie italienne", ("giuoco piano",)),
    ("Ruy Lopez", "partie espagnole", ("spanish",)),
    ("Sicilian Defense", "défense sicilienne", ()),
    ("French Defense", "défense française", ()),
    ("Caro-Kann Defense", "défense Caro-Kann", ()),
    ("Scandinavian Defense", "défense scandinave", ("center counter",)),
    ("Scotch Game", "partie écossaise", ()),
    ("King's Gambit", "gambit du roi", ()),
    ("King's Gambit Accepted", "gambit du roi accepté", ()),
    ("King's Gambit Declined", "gambit du roi refusé", ()),
    ("Vienna Game", "partie viennoise", ()),
    ("Pirc Defense", "défense Pirc", ()),
    ("Modern Defense", "défense moderne", ()),
    ("Alekhine Defense", "défense Alekhine", ()),
    ("Petrov's Defense", "défense Petrov", ("russian game", "petroff", "défense russe")),
    ("Philidor Defense", "défense Philidor", ()),
    ("Four Knights Game", "partie des quatre cavaliers", ()),
    ("Queen's Gambit", "gambit dame", ()),
    ("Queen's Gambit Declined", "gambit dame refusé", ("qgd",)),
    ("Queen's Gambit Accepted", "gambit dame accepté", ("qga",)),
    ("Slav Defense", "défense slave", ()),
    ("Semi-Slav Defense", "défense semi-slave", ()),
    ("King's Indian Defense", "défense indienne du roi", ("est-indienne",)),
    ("King's Indian Attack", "attaque indienne du roi", ()),
    ("Queen's Indian Defense", "défense ouest-indienne", ()),
    ("Nimzo-Indian Defense", "défense nimzo-indienne", ("nimzo",)),
    ("Grünfeld Defense", "défense Grünfeld", ("gruenfeld",)),
    ("Benoni Defense", "défense Benoni", ()),
    ("Dutch Defense", "défense hollandaise", ()),
    ("English Opening", "partie anglaise", ()),
    ("Catalan Opening", "ouverture catalane", ()),
    ("London System", "système de Londres", ()),
    ("Réti Opening", "ouverture Réti", ()),
    ("Queen's Pawn Game", "partie du pion dame", ()),
    ("King's Pawn Game", "partie du pion roi", ()),
]

_VARIATION_FR = {
    "accepted": "accepté", "declined": "refusé", "advance": "avance", "exchange": "échange",
    "classical": "classique", "closed": "fermée", "open": "ouverte", "modern": "moderne", "berlin": "berlinoise",
    "two": "deux", "knights": "cavaliers", "symmetrical": "symétrique", "main": "principale",
}

# Mots trop courants pour caractériser une ouverture
_GENERIC = {
    "defense", "defence", "opening", "variation", "variations", "game", "system", "attack", "line", "chess", "the", "of", "and",
    "ouverture", "variante", "variantes", "partie", "attaque", "systeme", "echecs", "de", "du", "des", "la", "le", "les", "et",
    "au", "aux", "en",
}


def fold(text: str) -> str:
    """Minuscules sans accents, pour comparer des titres."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", fold(text))


def key_words(text: str) -> tuple[str, ...]:
    """Mots caractéristiques (« Sicilian Defense » → « sicilian »)."""
    return tuple(w for w in words(text) if len(w) > 1 and w not in _GENERIC)


def contains(text_words: list[str], needles: tuple[str, ...]) -> bool:
    """Tous les mots recherchés sont dans le texte ; un début de mot suffit (« berlin » / « berlinoise »)."""
    return all(any(w.startswith(n) for w in text_words) for n in needles)


@dataclass(frozen=True)
class OpeningQuery:
    family: str
    variation: str | None
    family_fr: str
    variation_fr: str | None
    family_keys: tuple[tuple[str, ...], ...]
    variation_keys: tuple[tuple[str, ...], ...]

    @property
    def cache_key(self) -> str:
        return " ".join(words(f"{self.family} {self.variation or ''}"))

    def matches_family(self, text_words: list[str]) -> bool:
        return any(contains(text_words, keys) for keys in self.family_keys)

    def matches_variation(self, text_words: list[str]) -> bool:
        return not self.variation_keys or any(contains(text_words, keys) for keys in self.variation_keys)

    def search_text(self, lang: str) -> str:
        """Nom de l'ouverture + mots-clés pédagogiques, dans la langue des vidéos recherchées."""
        if lang == "fr":
            return " ".join(filter(None, [self.family_fr, self.variation_fr, "échecs ouverture explication cours"]))
        return " ".join(filter(None, [self.family, self.variation, "chess opening tutorial explanation"]))


def parse_opening(name: str) -> OpeningQuery:
    name = re.sub(r"[_\s]+", " ", name).strip()
    if not words(name):
        raise ValueError("Nom d'ouverture vide ou illisible.")
    family, _, rest = name.partition(":")
    family = family.strip()
    variation = rest.split(",")[0].strip() or None

    entry, leftover = _find_family(family)
    if entry:
        family, family_fr, aliases = entry
        variation = variation or leftover
        keys = [key_words(family), key_words(family_fr), *(key_words(a) for a in aliases)]
    else:
        family_fr = family
        keys = [key_words(family) or tuple(words(family))]

    variation_fr, variation_keys = None, ()
    if variation and key_words(variation):
        en = key_words(variation)
        fr = tuple(fold(_VARIATION_FR.get(w, w)) for w in en)
        variation_keys = tuple(dict.fromkeys([_without_gambit(en), _without_gambit(fr), *_hyphen_keys(variation)]))
        variation_fr = " ".join(_VARIATION_FR.get(fold(w), w) for w in variation.split() if fold(w) not in _GENERIC)
    else:
        variation = None
    return OpeningQuery(family, variation, family_fr, variation_fr, tuple(dict.fromkeys(keys)), variation_keys)


# Trop proches du langage courant (« une défense moderne », « le roi et son pion ») pour enrichir une question
_AMBIGUOUS = {"Modern Defense", "King's Pawn Game", "Queen's Pawn Game"}


def with_english_name(question: str) -> str:
    """Ajoute le nom anglais de l'ouverture citée : « gambit dame refusé » → « Queen's Gambit : … ».

    Les articles Wikichess sont en anglais ; sans ce nom, « gambit dame refusé » ramenait le gambit du roi.
    """
    entry, _ = _find_family(question)
    if entry is None or entry[0] in _AMBIGUOUS or contains(words(question), key_words(entry[0])):
        return question
    # « Accepted » / « Declined » rapprochent le gambit dame du gambit du roi : la famille suffit
    family = re.sub(r" (Accepted|Declined)$", "", entry[0])
    return f"{family} : {question}"


def _without_gambit(keys: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(k for k in keys if k != "gambit") or keys


def _hyphen_keys(variation: str) -> list[tuple[str, ...]]:
    """« Blackburne-Kostić » : chaque nom suffit (les vidéos disent plutôt « Blackburne Shilling »)."""
    return [(part,) for word in variation.split() if "-" in word for part in words(word) if len(part) >= 5]


def _find_family(text: str):
    """Famille du catalogue présente dans le texte (la plus précise) et mots restants (variante)."""
    text_words = words(text)
    best = None
    for entry in _CATALOG:
        for label in (entry[0], entry[1], *entry[2]):
            keys = key_words(label)
            if contains(text_words, keys) and (best is None or len(keys) > len(best[1])):
                best = (entry, keys)
    if best is None:
        return None, None
    entry, keys = best
    leftover = [t for t in text.split()
                if key_words(t) and not all(any(w.startswith(k) for k in keys) for w in key_words(t))]
    return entry, " ".join(leftover) or None
