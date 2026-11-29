from typing import Literal

from pydantic import BaseModel, Field

Side = Literal["white", "black"]
Database = Literal["masters", "lichess"]


class Opening(BaseModel):
    eco: str
    name: str


# --------------------------------------------------------------------------- Stockfish


class Score(BaseModel):
    """Évaluation du point de vue des Blancs (positif = avantage blanc)."""

    type: Literal["cp", "mate"] = Field(description="'cp' = centipawns, 'mate' = mat en N coups")
    value: int = Field(description="Centipawns, ou nombre de coups avant le mat (négatif = les Noirs matent)")
    pawns: float | None = Field(None, description="Équivalent en pions (cp / 100), absent si mat")
    label: str = Field(description="Lecture humaine, ex. '+0.35' ou '#-3'")


class EngineMove(BaseModel):
    uci: str
    san: str
    score: Score
    line: str = Field("", description="Variante principale du moteur en SAN, ex. '4...Qg5 5.Bxf7+ Kd8'")
    line_fr: str = Field("", description="Même variante en notation française, ex. '4...Dg5 5.Fxf7+ Rd8'")
    material_after_line: int | None = Field(
        None, description="Bilan matériel en fin de variante, en points (positif = avantage blanc)"
    )


class EvaluationResponse(BaseModel):
    fen: str
    side_to_move: Side
    depth: int
    score: Score | None = Field(None, description="Absent si la partie est terminée")
    best_move: EngineMove | None = None
    top_moves: list[EngineMove] = []
    game_over: str | None = Field(None, description="checkmate, stalemate, insufficient_material…")


# --------------------------------------------------------------------------- Lichess


class TheoryMove(BaseModel):
    uci: str
    san: str
    games: int
    white_wins: int
    draws: int
    black_wins: int
    white_pct: float
    draw_pct: float
    black_pct: float
    average_rating: int | None = None
    opening: Opening | None = None


class ReferenceGame(BaseModel):
    id: str
    url: str
    uci: str | None = None
    white: str
    white_rating: int | None = None
    black: str
    black_rating: int | None = None
    winner: Literal["white", "black"] | None = None
    year: int | None = None


class ExplorerResult(BaseModel):
    """Résultat brut normalisé de l'Opening Explorer Lichess."""

    database: Database
    total_games: int
    opening: Opening | None = None
    moves: list[TheoryMove] = []
    top_games: list[ReferenceGame] = []


class MovesResponse(BaseModel):
    fen: str
    side_to_move: Side
    is_theory: bool = Field(description="True si la position figure dans la base d'ouvertures")
    source: Literal["lichess", "stockfish"] = Field(
        description="'lichess' = coups théoriques ; 'stockfish' = repli moteur hors théorie"
    )
    database: Database
    opening: Opening | None = None
    total_games: int = 0
    moves: list[TheoryMove] = []
    top_games: list[ReferenceGame] = []
    engine: EvaluationResponse | None = Field(
        None, description="Évaluation Stockfish quand aucun coup théorique n'est trouvé"
    )
    warning: str | None = Field(None, description="Ex. Lichess indisponible, repli sur Stockfish")
