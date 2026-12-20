from fastapi import APIRouter

from app.api.v1 import agent, evaluate, health, moves, vector_search, videos

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(moves.router)
api_router.include_router(evaluate.router)
api_router.include_router(vector_search.router)
api_router.include_router(videos.router)
api_router.include_router(agent.router)
