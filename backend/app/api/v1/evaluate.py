from fastapi import APIRouter, Depends, Path, Query

from app.api.deps import get_stockfish
from app.schemas.chess import EvaluationResponse
from app.services.fen import parse_fen
from app.services.stockfish_engine import StockfishService

router = APIRouter(tags=["evaluate"])

FEN_DOC = (
    "Position au format FEN. Les espaces peuvent être encodés (%20) ou remplacés par '_', "
    "ex. `rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR_b_KQkq_-_0_1`."
)


@router.get("/evaluate/{fen:path}", response_model=EvaluationResponse, response_model_exclude_none=True)
async def evaluate_position(
    fen: str = Path(..., description=FEN_DOC),
    depth: int | None = Query(None, ge=1, le=30, description="Profondeur d'analyse (défaut : STOCKFISH_DEPTH)"),
    lines: int = Query(3, ge=1, le=5, description="Nombre de meilleurs coups renvoyés (MultiPV)"),
    stockfish: StockfishService = Depends(get_stockfish),
) -> EvaluationResponse:
    """Évalue la position avec Stockfish (score en centipawns du point de vue des Blancs)."""
    board = parse_fen(fen)
    return await stockfish.evaluate(board, depth=depth, lines=lines)
