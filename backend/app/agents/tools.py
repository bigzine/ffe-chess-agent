"""Outils mis à disposition de Claude par l'agent coach.

Chaque outil a un schéma JSON strict (`strict: true`, `additionalProperties: false`) : Claude ne
peut pas inventer de paramètres. L'exécution valide encore les entrées (FEN, coups) avec
python-chess avant d'appeler Lichess, Stockfish ou Milvus.
"""

import json
import logging
from dataclasses import dataclass, field

import chess

from app.services.errors import ExternalServiceError, InvalidFenError
from app.services.fen import parse_fen
from app.services.lichess import LichessExplorerService
from app.services.move_facts import describe_move, describe_san, describe_tension
from app.services.notation import to_french
from app.services.stockfish_engine import StockfishService
from app.services.youtube import YouTubeService

logger = logging.getLogger(__name__)

TOOLS: list[dict] = [
    {
        "name": "get_theory_moves",
        "description": (
            "Renvoie les coups théoriques d'une position depuis la base de parties de maîtres Lichess : "
            "nom de l'ouverture (code ECO), coups joués par les maîtres avec leur fréquence et leurs "
            "résultats. À utiliser pour une position différente de la position courante, par exemple "
            "après un coup que l'élève envisage. Ne renvoie rien si la position est hors théorie."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"fen": {"type": "string", "description": "Position au format FEN complet"}},
            "required": ["fen"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "analyze_move",
        "description": (
            "Joue un coup dans la position COURANTE de l'élève et évalue la position obtenue avec "
            "Stockfish, en indiquant aussi si ce coup fait partie de la théorie. À utiliser quand l'élève "
            "demande « et si je joue X ? » ou pour comparer plusieurs coups candidats. Le score est en "
            "centipawns du point de vue des Blancs."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"move": {"type": "string", "description": "Coup en notation SAN (ex. 'Nf3', 'exd5', 'O-O')"}},
            "required": ["move"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "evaluate_position",
        "description": (
            "Évalue une position avec le moteur Stockfish : score (centipawns du point de vue des Blancs, "
            "ou mat en N) et meilleurs coups. À utiliser pour une position hors théorie ou pour vérifier "
            "une affirmation tactique."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"fen": {"type": "string", "description": "Position au format FEN complet"}},
            "required": ["fen"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "search_opening_knowledge",
        "description": (
            "Recherche sémantique dans la base de connaissances sur les ouvertures (articles Wikichess) : "
            "histoire, idées stratégiques, plans typiques, noms des variantes. Renvoie des passages "
            "avec leur source. À utiliser pour expliquer le « pourquoi » d'une ouverture."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Question ou nom d'ouverture, en français ou en anglais"}},
            "required": ["query"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "search_opening_videos",
        "description": (
            "Cherche des vidéos YouTube pédagogiques sur une ouverture. À utiliser seulement si l'élève demande "
            "des vidéos sur une ouverture ou une variante absente de <videos>. L'application affiche elle-même "
            "les liens et le lecteur sous ta réponse."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"opening": {"type": "string", "description": "Nom anglais, ex. 'Sicilian Defense: Najdorf Variation'"}},
            "required": ["opening"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]


@dataclass
class ToolContext:
    board: chess.Board
    lichess: LichessExplorerService
    stockfish: StockfishService
    vector_search_graph: object
    engine_depth: int
    videos: YouTubeService | None = None
    max_videos: int = 3
    found_videos: list[dict] = field(default_factory=list)  # à afficher sous la réponse


class ToolError(Exception):
    """Erreur renvoyée à Claude dans un tool_result `is_error` (il peut corriger son appel)."""


async def execute_tool(name: str, tool_input: dict, ctx: ToolContext) -> tuple[str, list[dict]]:
    """Exécute un outil ; renvoie (contenu JSON pour Claude, sources à afficher à l'utilisateur)."""
    try:
        if name == "get_theory_moves":
            board = parse_fen(tool_input["fen"])
            result = await ctx.lichess.explore(board, max_moves=6, top_games=2)
            return _dump(_theory_summary(result, board)), []

        if name == "evaluate_position":
            board = parse_fen(tool_input["fen"])
            evaluation = await ctx.stockfish.evaluate(board, depth=ctx.engine_depth, lines=3)
            return _dump(_evaluation(evaluation, board)), []

        if name == "analyze_move":
            board = ctx.board.copy()
            try:
                move = board.parse_san(tool_input["move"])
            except ValueError as exc:
                legal = " ".join(sorted(board.san(m) for m in board.legal_moves))
                raise ToolError(f"Coup '{tool_input['move']}' illégal ou mal écrit. Coups légaux : {legal}") from exc
            san = board.san(move)
            facts = describe_move(board, move)
            board.push(move)
            evaluation = await ctx.stockfish.evaluate(board, depth=ctx.engine_depth, lines=2)
            theory = await ctx.lichess.explore(board, max_moves=3, top_games=0)
            return _dump({
                "move": san,
                "move_fr": to_french(san),
                "faits": facts,
                "fen_after": board.fen(),
                "position_after": describe_tension(board),
                "in_theory": bool(theory.moves) or theory.total_games > 0,
                "master_games_after_move": theory.total_games,
                "opening_after_move": theory.opening.model_dump() if theory.opening else None,
                "evaluation_after_move": _evaluation(evaluation, board),
            }), []

        if name == "search_opening_knowledge":
            final = await ctx.vector_search_graph.ainvoke({"query": tool_input["query"], "top_k": 3, "min_score": 0.3})
            passages = [_passage(r) for r in final["results"]]
            return _dump({"passages": passages}), [_source(r) for r in final["results"]]

        if name == "search_opening_videos":
            if ctx.videos is None:
                raise ToolError("Recherche de vidéos indisponible.")
            try:
                result = await ctx.videos.search(tool_input["opening"], limit=ctx.max_videos)
            except ValueError as exc:
                raise ToolError(str(exc)) from exc
            known = {v["id"] for v in ctx.found_videos}
            ctx.found_videos.extend(v.model_dump() for v in result.videos if v.id not in known)
            return _dump({
                "opening": result.opening, "variation": result.variation, "message": result.message,
                "videos": [{"title": v.title, "channel": v.channel, "duration": v.duration, "language": v.language}
                           for v in result.videos],
            }), []

        raise ToolError(f"Outil inconnu : {name}")
    except (InvalidFenError, ToolError) as exc:
        raise ToolError(str(exc)) from exc
    except ExternalServiceError as exc:
        raise ToolError(f"Service indisponible : {exc.message}") from exc


def _evaluation(evaluation, board: chess.Board) -> dict:
    """Évaluation Stockfish complétée par les faits vérifiés sur chaque coup proposé."""
    data = evaluation.model_dump(exclude_none=True)
    for move in data.get("top_moves", []):
        move["faits"] = describe_san(board, move["san"])
    return data


def _theory_summary(result, board: chess.Board) -> dict:
    return {
        "opening": result.opening.model_dump() if result.opening else None,
        "total_master_games": result.total_games,
        "moves": [
            {"san": m.san, "san_fr": to_french(m.san), "games": m.games, "white_pct": m.white_pct, "draw_pct": m.draw_pct,
             "black_pct": m.black_pct, "opening": m.opening.name if m.opening else None,
             "faits": describe_san(board, m.san)}
            for m in result.moves
        ],
        "reference_games": [
            {"white": g.white, "black": g.black, "year": g.year, "winner": g.winner, "url": g.url}
            for g in result.top_games
        ],
    }


def _passage(r: dict) -> dict:
    return {"variation": r.get("variation") or r["opening"], "eco": r["eco"], "line": r["line_pgn"],
            "text": r["text"], "url": r["url"], "score": round(r["score"], 3)}


def _source(r: dict) -> dict:
    return {"type": "wikichess", "title": r.get("variation") or r["opening"], "eco": r["eco"],
            "url": r["url"], "score": round(r["score"], 3)}


def _dump(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False)
