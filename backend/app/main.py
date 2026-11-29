import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.agents.vector_search_graph import build_vector_search_graph
from app.api.v1 import api_router
from app.core.config import get_settings
from app.services.errors import ExternalServiceError, InvalidFenError
from app.services.embeddings import EmbeddingService
from app.services.lichess import LichessExplorerService
from app.services.stockfish_engine import StockfishService
from app.services.vector_store import MilvusVectorStore

settings = get_settings()
logging.basicConfig(level=settings.log_level.upper())


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Services partagés : un client HTTP Lichess et un processus Stockfish par instance d'API
    app.state.lichess = LichessExplorerService(settings)
    app.state.stockfish = StockfishService(settings)
    # RAG : modèle d'embedding + Milvus, orchestrés par un graphe LangGraph
    app.state.embedder = EmbeddingService(settings)
    app.state.vector_store = MilvusVectorStore(settings)
    app.state.vector_search_graph = build_vector_search_graph(app.state.embedder, app.state.vector_store)
    if settings.embedding_preload:
        # En arrière-plan : l'API répond (healthcheck) pendant le chargement du modèle
        threading.Thread(target=app.state.embedder.preload, daemon=True).start()
    yield
    await app.state.lichess.close()
    app.state.stockfish.close()
    app.state.vector_store.close()


app = FastAPI(
    title="FFE Chess Agent API",
    version=settings.app_version,
    description="API de l'agent IA d'apprentissage des ouvertures (POC FFE).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(InvalidFenError)
async def invalid_fen_handler(_: Request, exc: InvalidFenError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(ExternalServiceError)
async def external_service_handler(_: Request, exc: ExternalServiceError) -> JSONResponse:
    headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message}, headers=headers)


app.include_router(api_router)


@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
    return {"message": "Hello World — FFE Chess Agent API", "docs": "/docs"}
