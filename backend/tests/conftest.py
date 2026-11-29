import os
import shutil

# Avant d'importer l'application : pas de chargement du modèle d'embedding pendant les tests
os.environ["EMBEDDING_PRELOAD"] = "false"

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app
from app.schemas.chess import EvaluationResponse, Score
from app.services.lichess import LichessExplorerService

START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
AFTER_E4_FEN = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"

STOCKFISH_PATH = os.environ.get("STOCKFISH_PATH", "/usr/games/stockfish")
requires_stockfish = pytest.mark.skipif(
    shutil.which(STOCKFISH_PATH) is None, reason="binaire Stockfish absent"
)


def make_settings(**overrides) -> Settings:
    values = {"lichess_min_interval_seconds": 0, "lichess_cache_ttl_seconds": 60, **overrides}
    return Settings(**values)


class FakeStockfish:
    """Remplace Stockfish dans les tests d'API qui ne testent pas le moteur."""

    def __init__(self):
        self.calls = 0

    async def evaluate(self, board, depth=None, lines=3):
        self.calls += 1
        return EvaluationResponse(
            fen=board.fen(),
            side_to_move="white" if board.turn else "black",
            depth=depth or 10,
            score=Score(type="cp", value=42, pawns=0.42, label="+0.42"),
        )

    def close(self):
        pass


class LichessMock:
    """Transport HTTP simulé : on choisit la réponse et on compte les appels."""

    def __init__(self, status=200, payload=None, exc: Exception | None = None):
        self.status, self.payload, self.exc = status, payload or {}, exc
        self.calls = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        if self.exc:
            raise self.exc
        return httpx.Response(self.status, json=self.payload)

    def service(self, **settings_overrides) -> LichessExplorerService:
        settings = make_settings(**settings_overrides)
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(self.handler), base_url=settings.lichess_explorer_url
        )
        return LichessExplorerService(settings, client=client)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def fake_stockfish(client):
    fake = FakeStockfish()
    client.app.state.stockfish = fake
    return fake


@pytest.fixture
def use_lichess(client):
    def _install(mock: LichessMock, **settings_overrides):
        client.app.state.lichess = mock.service(**settings_overrides)
        return mock

    return _install


MASTERS_AFTER_E4 = {
    "white": 100,
    "draws": 80,
    "black": 60,
    "opening": {"eco": "B00", "name": "King's Pawn"},
    "moves": [
        {"uci": "c7c5", "san": "c5", "averageRating": 2400, "white": 50, "draws": 40, "black": 30,
         "opening": {"eco": "B20", "name": "Sicilian Defense"}},
        {"uci": "e7e5", "san": "e5", "averageRating": 2410, "white": 40, "draws": 30, "black": 20,
         "opening": {"eco": "C20", "name": "King's Pawn Game"}},
        # Coup illégal (pion blanc) : doit être filtré par python-chess
        {"uci": "e2e4", "san": "e4", "white": 10, "draws": 10, "black": 10},
    ],
    "topGames": [
        {"uci": "e7e5", "id": "bjSF8DMw", "winner": None, "year": 2025,
         "white": {"name": "Nakamura, Hi", "rating": 2816}, "black": {"name": "Carlsen, M.", "rating": 2839}},
    ],
}
