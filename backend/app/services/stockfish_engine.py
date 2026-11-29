"""Encapsulation du moteur Stockfish (bibliothèque Python `stockfish`).

Le processus Stockfish n'est pas thread-safe : un verrou sérialise les analyses et
l'appel bloquant est exécuté dans un thread pour ne pas bloquer la boucle asyncio.
"""

import asyncio
import logging
import threading

import chess
from stockfish import Stockfish, StockfishException

from app.core.config import Settings
from app.schemas.chess import EngineMove, EvaluationResponse, Score
from app.services.errors import EngineUnavailableError
from app.services.fen import side_to_move
from app.services.notation import to_french
from app.services.position import material_balance

logger = logging.getLogger(__name__)

# Longueur des variantes renvoyées : assez pour montrer un piège, sans noyer le LLM
PV_MAX_PLIES = 8


class StockfishService:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._lock = threading.Lock()
        self._engine: Stockfish | None = None

    def _get_engine(self) -> Stockfish:
        if self._engine is None:
            try:
                self._engine = Stockfish(
                    path=self._settings.stockfish_path,
                    depth=self._settings.stockfish_depth,
                    parameters={
                        "Threads": self._settings.stockfish_threads,
                        "Hash": self._settings.stockfish_hash_mb,
                    },
                    # Scores toujours du point de vue des Blancs (convention de l'API), quel que
                    # soit le camp au trait (stockfish>=4 renvoie sinon le point de vue du trait)
                    turn_perspective=False,
                )
            except (FileNotFoundError, PermissionError, StockfishException) as exc:
                raise EngineUnavailableError(
                    f"Stockfish introuvable ou inutilisable ({self._settings.stockfish_path})."
                ) from exc
        return self._engine

    def close(self) -> None:
        if self._engine is not None:
            try:
                self._engine.send_quit_command()
            except Exception:  # noqa: BLE001 - arrêt best effort
                pass
            self._engine = None

    async def evaluate(self, board: chess.Board, depth: int | None = None, lines: int = 3) -> EvaluationResponse:
        depth = min(depth or self._settings.stockfish_depth, self._settings.stockfish_max_depth)
        return await asyncio.to_thread(self._evaluate_sync, board.copy(), depth, lines)

    def _evaluate_sync(self, board: chess.Board, depth: int, lines: int) -> EvaluationResponse:
        base = {"fen": board.fen(), "side_to_move": side_to_move(board), "depth": depth}

        outcome = board.outcome(claim_draw=False)
        if outcome is not None:
            return EvaluationResponse(**base, game_over=outcome.termination.name.lower(),
                                      score=_terminal_score(board, outcome))

        with self._lock:
            engine = self._get_engine()
            try:
                engine.set_depth(depth)
                engine.set_fen_position(board.fen())
                # Une seule recherche MultiPV : meilleurs coups + variantes principales (PV).
                # Le score de la position est celui du meilleur coup.
                top = engine.get_top_moves(lines, verbose=True)
            except StockfishException as exc:
                # Le processus a planté : on le relancera à la prochaine requête
                logger.exception("Stockfish a planté")
                self._engine = None
                raise EngineUnavailableError("Stockfish a cessé de répondre.") from exc

        top_moves = []
        for line in top:
            move = chess.Move.from_uci(line["Move"])
            if line.get("Mate") is not None:
                score = _score("mate", line["Mate"])
            else:
                score = _score("cp", line.get("Centipawn") or 0)
            pv_san, material = _pv_to_san(board, line.get("PVMoves") or "")
            top_moves.append(EngineMove(uci=line["Move"], san=board.san(move), score=score, line=pv_san,
                                        line_fr=to_french(pv_san), material_after_line=material))

        return EvaluationResponse(
            **base,
            score=top_moves[0].score if top_moves else None,
            best_move=top_moves[0] if top_moves else None,
            top_moves=top_moves,
        )


def _pv_to_san(board: chess.Board, pv: str, max_plies: int = PV_MAX_PLIES) -> tuple[str, int | None]:
    """Variante principale UCI ('d8g5 c4f7 e8d8') -> SAN numérotée ('4...Qg5 5.Bxf7+ Kd8')
    et bilan matériel en fin de variante (le LLM n'a pas à recompter les pièces)."""
    replay = board.copy(stack=False)
    moves = []
    for uci in pv.split()[:max_plies]:
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            break
        if move not in replay.legal_moves:
            break
        moves.append(move)
        replay.push(move)
    if not moves:
        return "", None
    return board.variation_san(moves), material_balance(replay)


def _score(kind: str, value: int) -> Score:
    """Valeurs du point de vue des Blancs (moteur configuré avec turn_perspective=False)."""
    if kind == "mate":
        return Score(type="mate", value=value, label=f"#{value}")
    return Score(type="cp", value=value, pawns=round(value / 100, 2), label=f"{value / 100:+.2f}")


def _terminal_score(board: chess.Board, outcome: chess.Outcome) -> Score:
    if outcome.winner is None:
        return _score("cp", 0)
    # Mat déjà sur l'échiquier : on le note #0, signe = camp gagnant
    return Score(type="mate", value=0, label="1-0" if outcome.winner == chess.WHITE else "0-1")
