from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.chess import EvaluationResponse, Opening, TheoryMove
from app.schemas.video import Video


class ChatRequest(BaseModel):
    session_id: str | None = Field(None, max_length=64, description="Session existante ; absente = nouvelle session")
    fen: str | None = Field(None, description="Position courante (FEN). Facultative si `moves` est fourni")
    moves: list[str] | None = Field(
        None, max_length=300,
        description="Coups joués depuis la position initiale (UCI 'e2e4' ou SAN 'e4'). "
        "Permet à l'agent de connaître l'historique de la partie.",
    )
    message: str | None = Field(None, max_length=2000, description="Question de l'élève ; absente = analyse de la position")
    player_color: Literal["white", "black"] | None = Field(
        None, description="Camp joué par l'élève (orientation de l'échiquier) ; absent = camp au trait"
    )

    @model_validator(mode="after")
    def _position_required(self):
        if not self.fen and not self.moves:
            raise ValueError("Fournir `fen` ou `moves`.")
        return self


class Source(BaseModel):
    type: str
    title: str
    eco: str = ""
    url: str
    score: float | None = None


class ToolCall(BaseModel):
    name: str
    input: dict
    error: str | None = None


class PositionInfo(BaseModel):
    fen: str
    side_to_move: str
    pgn: str = Field("", description="Coups joués (si `moves` a été fourni)")
    opening: Opening | None = None
    is_theory: bool


class ChatResponse(BaseModel):
    session_id: str
    reply: str | None = Field(description="Réponse du coach ; null si le LLM est indisponible (voir warnings)")
    position: PositionInfo
    theory_moves: list[TheoryMove] = []
    engine: EvaluationResponse | None = None
    sources: list[Source] = []
    videos: list[Video] = Field([], description="Vidéos YouTube proposées pour l'ouverture de la position")
    tool_calls: list[ToolCall] = []
    model: str
    usage: dict = {}
    warnings: list[str] = []


class SessionResponse(BaseModel):
    session_id: str
    created_at: str
    updated_at: str
    turns: int
    messages: list[dict]
