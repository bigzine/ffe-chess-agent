from fastapi import APIRouter, HTTPException, Request

from app.agents.prompts import DEFAULT_QUESTION
from app.core.config import get_settings
from app.schemas.agent import ChatRequest, ChatResponse, PositionInfo, SessionResponse
from app.services.errors import InvalidFenError
from app.services.fen import parse_fen, side_to_move
from app.services.position import board_from_moves, move_history_pgn

router = APIRouter(prefix="/agent", tags=["agent"])


@router.post("/chat", response_model=ChatResponse, response_model_exclude_none=True)
async def chat(body: ChatRequest, request: Request) -> ChatResponse:
    """Pose une question au coach sur la position courante (ou demande une analyse si `message` est vide).

    L'agent combine théorie Lichess, base de connaissances Wikichess (Milvus), Stockfish hors théorie
    et un LLM (Claude) ; l'échange est enregistré dans MongoDB sous `session_id`.
    """
    settings = get_settings()
    board = _resolve_board(body)
    store = request.app.state.conversation_store
    session_id = await store.get_or_create_session(body.session_id)

    final = await request.app.state.coach_graph.ainvoke({
        "session_id": session_id,
        "board": board,
        "question": (body.message or "").strip() or DEFAULT_QUESTION,
        "player_color": body.player_color,
        "warnings": [],
    })

    theory = final.get("theory")
    return ChatResponse(
        session_id=session_id,
        reply=final.get("reply"),
        position=PositionInfo(
            fen=board.fen(),
            side_to_move=side_to_move(board),
            pgn=move_history_pgn(board),
            opening=theory.opening if theory else None,
            is_theory=bool(theory and theory.moves),
        ),
        theory_moves=theory.moves if theory else [],
        engine=final.get("engine"),
        sources=final.get("sources", []),
        videos=final.get("videos", []),
        tool_calls=final.get("tool_calls", []),
        model=settings.anthropic_model,
        usage=final.get("usage", {}),
        warnings=final.get("warnings", []),
    )


@router.get("/sessions/{session_id}", response_model=SessionResponse)
async def get_session(session_id: str, request: Request) -> SessionResponse:
    """Historique d'une session d'entraînement (MongoDB)."""
    session = await request.app.state.conversation_store.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session inconnue.")
    for m in session["messages"]:
        m["created_at"] = m["created_at"].isoformat()
    return SessionResponse(
        session_id=session["session_id"],
        created_at=session["created_at"].isoformat(),
        updated_at=session["updated_at"].isoformat(),
        turns=session.get("turns", 0),
        messages=session["messages"],
    )


def _resolve_board(body: ChatRequest):
    if body.moves:
        board = board_from_moves(body.moves)
        if body.fen and parse_fen(body.fen).fen() != board.fen():
            # On compare sans les compteurs de coups, parfois approximatifs côté interface
            if parse_fen(body.fen).fen().split()[:4] != board.fen().split()[:4]:
                raise InvalidFenError("La FEN ne correspond pas aux coups fournis.")
        return board
    return parse_fen(body.fen)
