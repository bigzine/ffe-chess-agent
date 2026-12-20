"""Agent coach d'ouvertures : graphe LangGraph.

    START → load_history → gather_context → find_videos → call_model ──(tool_use)──→ run_tools ─┐
                                                              ↑                               │
                                                              └───────────────────────────────┘
                                         call_model ──(fin)──→ save_history → END

- load_history   : derniers échanges de la session (MongoDB) ;
- gather_context : théorie Lichess, puis passages Wikichess (Milvus) orientés par le nom de
                   l'ouverture ; si la position est hors théorie, évaluation Stockfish.
                   Ces données sont collectées sans attendre
                   que le LLM les demande : réponse plus rapide, moins de tokens, toujours ancrée ;
- find_videos    : vidéos YouTube sur l'ouverture (cache MongoDB, quota limité) ;
- call_model     : Claude (SDK Anthropic) reçoit la position décrite « à la Kaggle Game Arena »
                   (FEN + échiquier + coups joués + coups légaux) et le contexte ;
- run_tools      : exécute les outils demandés par Claude (coup envisagé, autre position, recherche) ;
- save_history   : enregistre le tour dans MongoDB.

Chaque source externe peut tomber en panne : l'agent continue avec les autres et le signale.
"""

import asyncio
import logging
from typing import Any, TypedDict

import anthropic
import chess
from langgraph.graph import END, START, StateGraph

from app.agents.prompts import SYSTEM_PROMPT
from app.agents.tools import TOOLS, ToolContext, ToolError, execute_tool
from app.core.config import Settings
from app.schemas.chess import EvaluationResponse, ExplorerResult
from app.services.conversation_store import ConversationStore
from app.services.errors import ExternalServiceError
from app.services.lichess import LichessExplorerService
from app.services.move_facts import describe_san, describe_tension
from app.services.notation import clean_llm_text, to_french
from app.services.position import describe_balance, describe_position
from app.services.stockfish_engine import StockfishService
from app.services.youtube import YouTubeService

logger = logging.getLogger(__name__)

REFUSAL_REPLY = (
    "Je ne peux pas répondre à cette demande. Revenons à ton entraînement : "
    "veux-tu que je t'explique la position actuelle ?"
)


class CoachState(TypedDict, total=False):
    # Entrées
    session_id: str
    board: chess.Board
    question: str
    player_color: str | None
    # Contexte collecté
    history: list[dict]
    theory: ExplorerResult | None
    engine: EvaluationResponse | None
    passages: list[dict]
    videos: list[dict]
    warnings: list[str]
    # Boucle LLM
    llm_messages: list[dict]
    last_response: Any
    rounds: int
    tool_calls: list[dict]
    sources: list[dict]
    usage: dict
    # Sortie
    reply: str | None
    stop_reason: str | None


def build_coach_graph(
    settings: Settings,
    llm: anthropic.AsyncAnthropic | None,
    lichess: LichessExplorerService,
    stockfish: StockfishService,
    vector_search_graph,
    store: ConversationStore,
    videos: YouTubeService | None = None,
):
    # ------------------------------------------------------------------ Contexte

    async def load_history(state: CoachState) -> CoachState:
        try:
            history = await store.recent_turns(state["session_id"], settings.agent_history_turns)
        except ExternalServiceError as exc:
            return {"history": [], "warnings": [*state.get("warnings", []), exc.message]}
        return {"history": history}

    async def gather_context(state: CoachState) -> CoachState:
        board, warnings = state["board"], list(state.get("warnings", []))

        async def theory():
            return await lichess.explore(board, max_moves=5, top_games=3)

        async def knowledge(opening=None):
            hint = f"{opening.name} ({opening.eco})" if opening else ""
            query = f"{hint} {state['question']}".strip()
            base = {"query": query, "top_k": 3, "min_score": settings.vector_search_min_score}
            # 1) article de la position exacte (filtre FEN)
            final = await vector_search_graph.ainvoke({**base, "fen": board.fen()})
            # 2) sinon, articles de la même famille ECO (ex. « D » : gambit dame, pas gambit du roi)
            if final.get("filters_relaxed") and opening:
                final = await vector_search_graph.ainvoke({**base, "eco": opening.eco[0]})
            return final["results"]

        result: CoachState = {"theory": None, "engine": None, "passages": []}
        # Théorie d'abord (rapide, en cache) : le nom de l'ouverture renvoyé par Lichess oriente la
        # recherche documentaire quand la position exacte n'a pas d'article Wikichess.
        try:
            result["theory"] = await theory()
        except ExternalServiceError as exc:
            warnings.append(f"Théorie Lichess indisponible : {exc.message}")
        opening = result["theory"].opening if result["theory"] else None
        [knowledge_res] = await asyncio.gather(knowledge(opening), return_exceptions=True)
        if isinstance(knowledge_res, Exception):
            warnings.append(f"Base de connaissances indisponible : {_message(knowledge_res)}")
        else:
            result["passages"] = knowledge_res

        # Hors théorie (ou théorie inconnue) : on fait appel au moteur
        if result["theory"] is None or not result["theory"].moves:
            try:
                result["engine"] = await stockfish.evaluate(board, depth=settings.agent_engine_depth, lines=3)
            except ExternalServiceError as exc:
                warnings.append(f"Stockfish indisponible : {exc.message}")

        result["warnings"] = warnings
        result["sources"] = [
            {"type": "wikichess", "title": p.get("variation") or p["opening"], "eco": p["eco"],
             "url": p["url"], "score": round(p["score"], 3)}
            for p in result["passages"]
        ]
        return result

    async def find_videos(state: CoachState) -> CoachState:
        """Vidéos sur l'ouverture jouée. Une panne ou un quota épuisé n'empêche jamais le coach de répondre."""
        if videos is None:
            return {"videos": []}
        theory = state.get("theory")
        opening = theory.opening if theory else None
        if opening is None and theory is not None:
            opening = await last_named_opening(state["board"])
        if opening is None:
            return {"videos": []}
        try:
            found = await videos.search(opening.name, limit=settings.agent_max_videos)
        except ExternalServiceError as exc:
            return {"videos": [], "warnings": [*state.get("warnings", []), f"Vidéos indisponibles : {exc.message}"]}
        return {"videos": [v.model_dump() for v in found.videos]}

    async def last_named_opening(board: chess.Board, max_plies: int = 4):
        """Lichess ne nomme pas toutes les positions : on remonte de quelques demi-coups."""
        previous = board.copy()
        for _ in range(min(max_plies, len(previous.move_stack))):
            previous.pop()
            try:
                result = await lichess.explore(previous, max_moves=5, top_games=3)
            except ExternalServiceError:
                return None
            if result.opening:
                return result.opening
        return None

    # ------------------------------------------------------------------ LLM

    async def call_model(state: CoachState) -> CoachState:
        if llm is None:
            return {"reply": None, "stop_reason": "llm_unavailable",
                    "warnings": [*state.get("warnings", []),
                                 "LLM non configuré : renseignez ANTHROPIC_API_KEY dans .env."]}

        messages = state.get("llm_messages") or _initial_messages(state)
        rounds = state.get("rounds", 0)
        allow_tools = rounds < settings.agent_max_tool_rounds
        try:
            response = await llm.messages.create(
                model=settings.anthropic_model,
                max_tokens=settings.anthropic_max_tokens,
                system=SYSTEM_PROMPT,
                tools=TOOLS,
                # Après N tours d'outils, on demande la réponse finale
                tool_choice={"type": "auto"} if allow_tools else {"type": "none"},
                output_config={"effort": settings.anthropic_effort},
                cache_control={"type": "ephemeral"},
                messages=messages,
            )
        except anthropic.AuthenticationError:
            return _llm_failure(state, "clé ANTHROPIC_API_KEY invalide.")
        except anthropic.RateLimitError:
            return _llm_failure(state, "limite de requêtes Anthropic atteinte, réessayez dans un instant.")
        except anthropic.APITimeoutError:
            return _llm_failure(state, "le LLM n'a pas répondu à temps.")
        except anthropic.APIConnectionError:
            return _llm_failure(state, "API Anthropic injoignable.")
        except anthropic.APIStatusError as exc:
            return _llm_failure(state, f"erreur API Anthropic ({exc.status_code}).")

        usage = _add_usage(state.get("usage", {}), response.usage)
        return {
            "llm_messages": [*messages, {"role": "assistant", "content": response.content}],
            "last_response": response,
            "stop_reason": response.stop_reason,
            "usage": usage,
        }

    async def run_tools(state: CoachState) -> CoachState:
        ctx = ToolContext(board=state["board"], lichess=lichess, stockfish=stockfish,
                          vector_search_graph=vector_search_graph, engine_depth=settings.agent_engine_depth,
                          videos=videos, max_videos=settings.agent_max_videos)
        blocks = [b for b in state["last_response"].content if b.type == "tool_use"]

        async def run(block):
            try:
                content, sources = await execute_tool(block.name, block.input, ctx)
                return {"type": "tool_result", "tool_use_id": block.id, "content": content}, sources, None
            except ToolError as exc:
                return ({"type": "tool_result", "tool_use_id": block.id, "content": str(exc), "is_error": True},
                        [], str(exc))

        # Outils exécutés en parallèle ; tous les résultats renvoyés dans un seul message
        outcomes = await asyncio.gather(*(run(b) for b in blocks))
        tool_calls = list(state.get("tool_calls", []))
        sources = list(state.get("sources", []))
        for block, (_, new_sources, error) in zip(blocks, outcomes, strict=True):
            tool_calls.append({"name": block.name, "input": block.input, "error": error})
            sources.extend(s for s in new_sources if s["url"] not in {x["url"] for x in sources})
        return {
            "llm_messages": [*state["llm_messages"], {"role": "user", "content": [o[0] for o in outcomes]}],
            "rounds": state.get("rounds", 0) + 1,
            "tool_calls": tool_calls,
            "sources": sources,
            # Vidéos demandées explicitement par l'élève en premier
            "videos": _merge_videos(ctx.found_videos, state.get("videos", [])),
        }

    def route_after_model(state: CoachState) -> str:
        if state.get("stop_reason") == "tool_use":
            return "run_tools"
        return "save_history"

    # ------------------------------------------------------------------ Sortie

    async def save_history(state: CoachState) -> CoachState:
        reply = state.get("reply")
        stop_reason = state.get("stop_reason")
        if stop_reason == "refusal":
            reply = REFUSAL_REPLY
        elif state.get("last_response") is not None and reply is None:
            reply = "\n".join(b.text for b in state["last_response"].content if b.type == "text").strip() or None
            reply = clean_llm_text(reply) if reply else None
            if stop_reason == "max_tokens" and reply:
                reply += "\n\n(réponse tronquée)"

        if reply is not None:
            board = state["board"]
            await store.save_turn(
                state["session_id"],
                user_doc={"content": state["question"], "fen": board.fen(), "player_color": state.get("player_color"),
                          "moves_uci": [m.uci() for m in board.move_stack]},
                assistant_doc={"content": reply, "fen": board.fen(), "sources": state.get("sources", []),
                               "videos": state.get("videos", []),
                               "tool_calls": state.get("tool_calls", []), "usage": state.get("usage", {}),
                               "model": settings.anthropic_model, "stop_reason": stop_reason},
            )
        return {"reply": reply}

    graph = StateGraph(CoachState)
    graph.add_node("load_history", load_history)
    graph.add_node("gather_context", gather_context)
    graph.add_node("find_videos", find_videos)
    graph.add_node("call_model", call_model)
    graph.add_node("run_tools", run_tools)
    graph.add_node("save_history", save_history)
    graph.add_edge(START, "load_history")
    graph.add_edge("load_history", "gather_context")
    graph.add_edge("gather_context", "find_videos")
    graph.add_edge("find_videos", "call_model")
    graph.add_conditional_edges("call_model", route_after_model, ["run_tools", "save_history"])
    graph.add_edge("run_tools", "call_model")
    graph.add_edge("save_history", END)
    return graph.compile()


# ---------------------------------------------------------------------- Construction du prompt


def _initial_messages(state: CoachState) -> list[dict]:
    messages: list[dict] = []
    # Historique : paires utilisateur / agent, en texte simple
    history = state.get("history", [])
    for i in range(0, len(history) - 1, 2):
        user, assistant = history[i], history[i + 1]
        if user["role"] == "user" and assistant["role"] == "assistant":
            messages.append({"role": "user", "content": f"[Position : {user.get('fen')}]\n{user['content']}"})
            messages.append({"role": "assistant", "content": assistant["content"]})
    messages.append({"role": "user", "content": build_turn_content(state)})
    return messages


def build_turn_content(state: CoachState) -> str:
    board = state["board"]
    to_move = "white" if board.turn == chess.WHITE else "black"
    color = state.get("player_color")
    label = {"white": "les Blancs", "black": "les Noirs"}
    if color:
        player = f"L'élève joue {label[color]}" + (" (c'est à lui de jouer)." if color == to_move
                                                    else " (c'est à son adversaire de jouer).")
    else:
        player = f"Camp de l'élève non précisé : on suppose qu'il joue {label[to_move]}, le camp au trait."
    parts = [f"<position>\n{player}\n{describe_position(board)}\n"
             + "\n".join(describe_tension(board)) + "\n</position>"]

    theory = state.get("theory")
    if theory is None:
        parts.append("<theorie_lichess>Indisponible.</theorie_lichess>")
    elif not theory.moves:
        parts.append("<theorie_lichess>Aucune partie de maître dans cette position : hors théorie.</theorie_lichess>")
    else:
        lines = [f"Ouverture : {theory.opening.name} ({theory.opening.eco})" if theory.opening else "Ouverture : non nommée",
                 f"Parties de maîtres dans cette position : {theory.total_games}"]
        for m in theory.moves:
            lines.append(f"- {_fr(m.san)} : {m.games} parties ({round(100 * m.games / max(theory.total_games, 1))} %), "
                         f"Blancs {m.white_pct} % / nulle {m.draw_pct} % / Noirs {m.black_pct} %"
                         + (f", mène à : {m.opening.name}" if m.opening else "")
                         + f"\n  faits : {describe_san(board, m.san)}")
        for g in theory.top_games:
            lines.append(f"Partie de référence : {g.white} – {g.black} ({g.year}) {g.url}")
        parts.append("<theorie_lichess>\n" + "\n".join(lines) + "\n</theorie_lichess>")

    engine = state.get("engine")
    if engine is not None and engine.score is not None:
        lines = [f"Évaluation (profondeur {engine.depth}, point de vue des Blancs) : {engine.score.label}"]
        lines += [f"- {_fr(m.san)} : {m.score.label}" + _line_details(m)
                  + f"\n  faits : {describe_san(board, m.san)}" for m in engine.top_moves]
        parts.append("<moteur>\n" + "\n".join(lines) + "\n</moteur>")
    elif engine is not None and engine.game_over:
        parts.append(f"<moteur>Partie terminée : {engine.game_over}</moteur>")

    passages = state.get("passages") or []
    if passages:
        lines = [f"[{i}] {p.get('variation') or p['opening']} ({p['eco']}, {p['line_pgn']}) : {p['text']} — {p['url']}"
                 for i, p in enumerate(passages, start=1)]
        parts.append("<connaissances>\n" + "\n".join(lines) + "\n</connaissances>")

    videos = state.get("videos") or []
    if videos:
        lines = [f"- « {v['title']} » — {v['channel']} ({v['duration']}, langue : {v['language'] or 'inconnue'})"
                 for v in videos]
        parts.append("<videos>\n" + "\n".join(lines) + "\n</videos>")

    parts.append(f"<question>\n{state['question']}\n</question>")
    return "\n\n".join(parts)


def _fr(san: str) -> str:
    """Coup en notation française, suivi du SAN anglais à utiliser dans les outils s'il diffère."""
    fr = to_french(san)
    return fr if fr == san else f"{fr} [{san}]"


def _line_details(m) -> str:
    if not m.line_fr:
        return ""
    material = f" (bilan matériel en fin de variante : {describe_balance(m.material_after_line)})" \
        if m.material_after_line is not None else ""
    return f" ; variante : {m.line_fr}{material}"


def _merge_videos(first: list[dict], others: list[dict]) -> list[dict]:
    merged = {v["id"]: v for v in others}
    return [*first, *(v for i, v in merged.items() if i not in {f["id"] for f in first})]


def _message(exc: Exception) -> str:
    return getattr(exc, "message", None) or str(exc)


def _llm_failure(state: CoachState, message: str) -> CoachState:
    logger.warning("Appel LLM impossible : %s", message)
    return {"reply": None, "stop_reason": "llm_error", "last_response": None,
            "warnings": [*state.get("warnings", []), f"LLM indisponible : {message}"]}


def _add_usage(total: dict, usage) -> dict:
    keys = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
    return {k: total.get(k, 0) + (getattr(usage, k, 0) or 0) for k in keys}
