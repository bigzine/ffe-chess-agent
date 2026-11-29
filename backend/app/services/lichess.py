"""Client de l'Opening Explorer Lichess (https://lichess.org/api#tag/Opening-Explorer).

Bonnes pratiques Lichess respectées :
- une seule requête à la fois (verrou + intervalle minimal entre deux appels) ;
- après un HTTP 429, pause d'une minute avant toute nouvelle requête ;
- cache mémoire des réponses : une même position n'est demandée qu'une fois par TTL.
"""

import asyncio
import logging
import time

import chess
import httpx

from app.core.config import Settings
from app.schemas.chess import Database, ExplorerResult, Opening, ReferenceGame, TheoryMove
from app.services.errors import (
    LichessRateLimitError,
    LichessTimeoutError,
    LichessUnavailableError,
)

logger = logging.getLogger(__name__)


class LichessExplorerService:
    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None):
        self._settings = settings
        headers = {"Accept": "application/json", "User-Agent": f"{settings.app_name}/{settings.app_version}"}
        if settings.lichess_api_token:
            headers["Authorization"] = f"Bearer {settings.lichess_api_token}"
        self._client = client or httpx.AsyncClient(
            base_url=settings.lichess_explorer_url,
            timeout=httpx.Timeout(settings.lichess_timeout_seconds),
            headers=headers,
        )
        self._lock = asyncio.Lock()
        self._last_request_at = 0.0
        self._blocked_until = 0.0
        self._cache: dict[tuple, tuple[float, ExplorerResult]] = {}

    async def close(self) -> None:
        await self._client.aclose()

    async def explore(
        self,
        board: chess.Board,
        database: Database = "masters",
        max_moves: int = 10,
        top_games: int = 5,
    ) -> ExplorerResult:
        fen = board.fen()
        key = (database, fen, max_moves, top_games)
        cached = self._cache.get(key)
        if cached and cached[0] > time.monotonic():
            return cached[1]

        params: dict[str, str | int] = {"fen": fen, "moves": max_moves, "topGames": top_games}
        if database == "lichess":
            params["recentGames"] = 0

        data = await self._get(f"/{database}", params)
        result = self._parse(board, database, data)
        self._cache[key] = (time.monotonic() + self._settings.lichess_cache_ttl_seconds, result)
        return result

    # ------------------------------------------------------------------ HTTP

    async def _get(self, path: str, params: dict) -> dict:
        async with self._lock:
            now = time.monotonic()
            if now < self._blocked_until:
                raise LichessRateLimitError(
                    "Limite de requêtes Lichess atteinte, réessayez plus tard.",
                    retry_after=int(self._blocked_until - now) + 1,
                )
            wait = self._settings.lichess_min_interval_seconds - (now - self._last_request_at)
            if wait > 0:
                await asyncio.sleep(wait)

            try:
                response = await self._client.get(path, params=params)
            except httpx.TimeoutException as exc:
                raise LichessTimeoutError("Lichess n'a pas répondu à temps.") from exc
            except httpx.HTTPError as exc:
                raise LichessUnavailableError(f"Lichess injoignable : {exc}") from exc
            finally:
                self._last_request_at = time.monotonic()

            if response.status_code == 429:
                cooldown = self._settings.lichess_rate_limit_cooldown_seconds
                self._blocked_until = time.monotonic() + cooldown
                logger.warning("Lichess HTTP 429 : pause de %ss", cooldown)
                raise LichessRateLimitError(
                    "Limite de requêtes Lichess atteinte, réessayez plus tard.", retry_after=cooldown
                )
            if response.status_code == 401:
                raise LichessUnavailableError(
                    "Lichess exige une authentification pour cette base : définissez LICHESS_API_TOKEN "
                    "ou utilisez database=masters."
                )
            if response.status_code >= 400:
                raise LichessUnavailableError(f"Lichess a répondu HTTP {response.status_code}.")
            try:
                return response.json()
            except ValueError as exc:
                raise LichessUnavailableError("Réponse Lichess illisible.") from exc

    # ------------------------------------------------------------------ Parsing

    @staticmethod
    def _parse(board: chess.Board, database: Database, data: dict) -> ExplorerResult:
        moves: list[TheoryMove] = []
        for m in data.get("moves", []):
            # On ne garde que les coups légaux dans la position (contrôle python-chess)
            try:
                move = chess.Move.from_uci(m["uci"])
            except (KeyError, ValueError):
                continue
            if move not in board.legal_moves:
                continue
            w, d, b = m.get("white", 0), m.get("draws", 0), m.get("black", 0)
            total = w + d + b
            moves.append(
                TheoryMove(
                    uci=m["uci"],
                    san=board.san(move),
                    games=total,
                    white_wins=w,
                    draws=d,
                    black_wins=b,
                    white_pct=_pct(w, total),
                    draw_pct=_pct(d, total),
                    black_pct=_pct(b, total),
                    average_rating=m.get("averageRating"),
                    opening=_opening(m.get("opening")),
                )
            )

        games: list[ReferenceGame] = []
        for g in data.get("topGames", []):
            if not g.get("id"):
                continue
            white, black = g.get("white") or {}, g.get("black") or {}
            games.append(
                ReferenceGame(
                    id=g["id"],
                    url=f"https://lichess.org/{g['id']}",
                    uci=g.get("uci"),
                    white=white.get("name", "?"),
                    white_rating=white.get("rating"),
                    black=black.get("name", "?"),
                    black_rating=black.get("rating"),
                    winner=g.get("winner"),
                    year=g.get("year"),
                )
            )

        total_games = data.get("white", 0) + data.get("draws", 0) + data.get("black", 0)
        return ExplorerResult(
            database=database,
            total_games=total_games,
            opening=_opening(data.get("opening")),
            moves=moves,
            top_games=games,
        )


def _pct(part: int, total: int) -> float:
    return round(100 * part / total, 1) if total else 0.0


def _opening(raw: dict | None) -> Opening | None:
    if raw and raw.get("eco") and raw.get("name"):
        return Opening(eco=raw["eco"], name=raw["name"])
    return None
