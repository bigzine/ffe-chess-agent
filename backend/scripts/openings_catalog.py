"""Ouvertures à collecter sur Wikichess.

Wikichess est un arbre de positions : chaque page correspond à une position et les coups
possibles sont des liens vers les pages suivantes. Une ligne est donc décrite par sa suite de
coups en notation SAN (le scraper la suit depuis la position initiale) et son nom français :
les articles Wikichess sont en anglais, le nom français enrichit l'en-tête des chunks.

Pour chaque ouverture, on collecte la position "mère" et quelques variantes principales afin
d'obtenir plusieurs articles (le texte d'une page Wikichess est souvent court).
"""

OPENINGS: list[dict] = [
    {
        "family": "Partie italienne",
        "family_en": "Italian Game",
        "lines": [
            ("e4 e5 Nf3 Nc6 Bc4", "Partie italienne"),
            ("e4 e5 Nf3 Nc6 Bc4 Bc5", "Giuoco Piano"),
            ("e4 e5 Nf3 Nc6 Bc4 Bc5 c3", "Giuoco Piano, variante principale (4.c3)"),
            ("e4 e5 Nf3 Nc6 Bc4 Bc5 b4", "Gambit Evans"),
            ("e4 e5 Nf3 Nc6 Bc4 Nf6", "Défense des deux cavaliers"),
        ],
    },
    {
        "family": "Partie espagnole",
        "family_en": "Ruy Lopez (Spanish Game)",
        "lines": [
            ("e4 e5 Nf3 Nc6 Bb5", "Partie espagnole (Ruy Lopez)"),
            ("e4 e5 Nf3 Nc6 Bb5 a6", "Espagnole, défense Morphy (3...a6)"),
            ("e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O", "Espagnole fermée"),
            ("e4 e5 Nf3 Nc6 Bb5 a6 Bxc6", "Espagnole, variante d'échange"),
            ("e4 e5 Nf3 Nc6 Bb5 Nf6", "Espagnole, défense berlinoise"),
        ],
    },
    {
        "family": "Défense sicilienne",
        "family_en": "Sicilian Defense",
        "lines": [
            ("e4 c5", "Défense sicilienne"),
            ("e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6", "Sicilienne Najdorf"),
            ("e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 g6", "Sicilienne, variante du Dragon"),
            ("e4 c5 Nf3 Nc6 d4 cxd4 Nxd4", "Sicilienne ouverte (2...Nc6)"),
            ("e4 c5 Nf3 e6", "Sicilienne Taimanov / Kan (Paulsen)"),
            ("e4 c5 c3", "Sicilienne Alapin (2.c3)"),
            ("e4 c5 Nc3", "Sicilienne fermée"),
        ],
    },
    {
        "family": "Défense française",
        "family_en": "French Defense",
        "lines": [
            ("e4 e6", "Défense française"),
            ("e4 e6 d4 d5", "Française, position principale"),
            ("e4 e6 d4 d5 e5", "Française, variante d'avance"),
            ("e4 e6 d4 d5 Nc3 Bb4", "Française Winawer"),
            ("e4 e6 d4 d5 Nd2", "Française Tarrasch"),
            ("e4 e6 d4 d5 exd5", "Française, variante d'échange"),
        ],
    },
    {
        "family": "Défense Caro-Kann",
        "family_en": "Caro-Kann Defense",
        "lines": [
            ("e4 c6", "Défense Caro-Kann"),
            ("e4 c6 d4 d5", "Caro-Kann, position principale"),
            ("e4 c6 d4 d5 e5", "Caro-Kann, variante d'avance"),
            ("e4 c6 d4 d5 Nc3 dxe4 Nxe4", "Caro-Kann classique"),
            ("e4 c6 d4 d5 exd5 cxd5", "Caro-Kann, variante d'échange"),
        ],
    },
    {
        "family": "Défense scandinave",
        "family_en": "Scandinavian Defense",
        "lines": [("e4 d5", "Défense scandinave"), ("e4 d5 exd5 Qxd5", "Scandinave, reprise de la dame (2...Dxd5)"), ("e4 d5 exd5 Nf6", "Scandinave moderne (2...Cf6)")],
    },
    {
        "family": "Partie écossaise",
        "family_en": "Scotch Game",
        "lines": [("e4 e5 Nf3 Nc6 d4", "Partie écossaise"), ("e4 e5 Nf3 Nc6 d4 exd4 Nxd4", "Écossaise, variante principale")],
    },
    {
        "family": "Gambit du roi",
        "family_en": "King's Gambit",
        "lines": [("e4 e5 f4", "Gambit du roi"), ("e4 e5 f4 exf4", "Gambit du roi accepté"), ("e4 e5 f4 Bc5", "Gambit du roi refusé (2...Fc5)")],
    },
    {
        "family": "Défense Pirc et Moderne",
        "family_en": "Pirc / Modern Defense",
        "lines": [("e4 d6", "Défense Pirc"), ("e4 d6 d4 Nf6 Nc3 g6", "Pirc, variante principale"), ("e4 g6", "Défense moderne")],
    },
    {
        "family": "Gambit dame",
        "family_en": "Queen's Gambit",
        "lines": [
            ("d4 d5 c4", "Gambit dame"),
            ("d4 d5 c4 e6", "Gambit dame refusé"),
            ("d4 d5 c4 dxc4", "Gambit dame accepté"),
            ("d4 d5 c4 c6", "Défense slave"),
            ("d4 d5 c4 e6 Nc3 Nf6 Bg5", "Gambit dame refusé, variante orthodoxe"),
        ],
    },
    {
        "family": "Défense indienne du roi",
        "family_en": "King's Indian Defense",
        "lines": [("d4 Nf6 c4 g6", "Défense indienne du roi"), ("d4 Nf6 c4 g6 Nc3 Bg7 e4 d6", "Indienne du roi, variante classique"), ("d4 Nf6 c4 g6 Nc3 d5", "Défense Grünfeld")],
    },
    {
        "family": "Défense nimzo-indienne",
        "family_en": "Nimzo-Indian Defense",
        "lines": [("d4 Nf6 c4 e6 Nc3 Bb4", "Défense nimzo-indienne"), ("d4 Nf6 c4 e6 Nf3 b6", "Défense ouest-indienne")],
    },
    {
        "family": "Partie anglaise",
        "family_en": "English Opening",
        "lines": [("c4", "Partie anglaise"), ("c4 e5", "Anglaise, sicilienne inversée (1...e5)"), ("c4 c5", "Anglaise symétrique"), ("c4 Nf6", "Anglaise, défense indienne (1...Cf6)")],
    },
    {
        "family": "Défense hollandaise",
        "family_en": "Dutch Defense",
        "lines": [("d4 f5", "Défense hollandaise"), ("d4 f5 c4 Nf6 g3", "Hollandaise, fianchetto (Leningrad / Stonewall)")],
    },
    {
        "family": "Système de Londres et ouvertures du pion dame",
        "family_en": "Queen's Pawn Game / London System",
        "lines": [("d4", "Ouverture du pion dame"), ("d4 d5", "Partie du pion dame (1...d5)"), ("d4 d5 Bf4", "Système de Londres"), ("d4 Nf6", "Défenses indiennes")],
    },
]
