from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.core.config import Settings, get_settings
from app.schemas.search import SearchResult, VectorSearchResponse
from app.services.fen import parse_fen

router = APIRouter(tags=["vector-search"])


@router.get("/vector-search", response_model=VectorSearchResponse)
async def vector_search(
    request: Request,
    q: str = Query(..., min_length=2, max_length=500, description="Question ou nom d'ouverture, ex. « défense sicilienne Najdorf »"),
    top_k: int | None = Query(None, ge=1, le=20, description="Nombre de passages renvoyés"),
    eco: str | None = Query(None, max_length=3, description="Filtre sur le code ECO (préfixe), ex. 'B' ou 'C6'"),
    fen: str | None = Query(None, description="Filtre sur une position exacte (FEN, espaces ou '_')"),
    min_score: float | None = Query(None, ge=0, le=1, description="Score cosinus minimal"),
    settings: Settings = Depends(get_settings),
) -> VectorSearchResponse:
    """Recherche sémantique dans les articles Wikichess indexés dans Milvus (orchestrée par LangGraph)."""
    filters = {}
    if eco:
        filters["eco"] = eco.upper()
    if fen:
        filters["fen"] = parse_fen(fen).fen()

    state = {
        "query": q.strip(),
        "top_k": top_k or settings.vector_search_default_top_k,
        "min_score": settings.vector_search_min_score if min_score is None else min_score,
        **filters,
    }
    try:
        final = await request.app.state.vector_search_graph.ainvoke(state)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return VectorSearchResponse(
        query=state["query"],
        model=request.app.state.embedder.model_name,
        collection=request.app.state.vector_store.collection,
        filters=filters,
        filters_relaxed=final.get("filters_relaxed", False),
        results=[
            SearchResult(chunk_id=r["id"], **{k: r[k] for k in SearchResult.model_fields if k in r})
            for r in final["results"]
        ],
        context=final.get("context", ""),
    )
