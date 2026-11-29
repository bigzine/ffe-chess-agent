import logging

from fastapi import APIRouter, Depends, Path, Query

from app.api.deps import get_lichess, get_stockfish
from app.api.v1.evaluate import FEN_DOC
from app.schemas.chess import Database, MovesResponse
from app.services.errors import ExternalServiceError
from app.services.fen import parse_fen, side_to_move
from app.services.lichess import LichessExplorerService
from app.services.stockfish_engine import StockfishService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["moves"])


@router.get("/moves/{fen:path}", response_model=MovesResponse, response_model_exclude_none=True)
async def theory_moves(
    fen: str = Path(..., description=FEN_DOC),
    database: Database = Query("masters", description="'masters' (parties de maîtres) ou 'lichess' (jeton requis)"),
    max_moves: int = Query(10, ge=1, le=20, description="Nombre maximal de coups théoriques"),
    top_games: int = Query(5, ge=0, le=15, description="Nombre de parties de référence"),
    fallback: bool = Query(True, description="Évaluer avec Stockfish si la position est hors théorie"),
    lichess: LichessExplorerService = Depends(get_lichess),
    stockfish: StockfishService = Depends(get_stockfish),
) -> MovesResponse:
    """Coups théoriques de la position (Lichess Opening Explorer).

    Si aucun coup théorique n'est trouvé — ou si Lichess est indisponible — la position est
    évaluée par Stockfish (champ `engine`).
    """
    board = parse_fen(fen)
    base = {"fen": board.fen(), "side_to_move": side_to_move(board), "database": database}

    warning = None
    try:
        explorer = await lichess.explore(board, database=database, max_moves=max_moves, top_games=top_games)
    except ExternalServiceError as exc:
        if not fallback:
            raise
        logger.warning("Lichess indisponible, repli sur Stockfish : %s", exc.message)
        explorer, warning = None, f"{exc.message} Repli sur l'évaluation Stockfish."

    if explorer and explorer.moves:
        return MovesResponse(
            **base,
            is_theory=True,
            source="lichess",
            opening=explorer.opening,
            total_games=explorer.total_games,
            moves=explorer.moves,
            top_games=explorer.top_games,
        )

    # Hors théorie (ou Lichess indisponible) : on passe la main au moteur
    engine = await stockfish.evaluate(board) if fallback else None
    return MovesResponse(
        **base,
        is_theory=False,
        source="stockfish" if engine else "lichess",
        opening=explorer.opening if explorer else None,
        total_games=explorer.total_games if explorer else 0,
        top_games=explorer.top_games if explorer else [],
        engine=engine,
        warning=warning,
    )
