from fastapi import APIRouter

from app.api.v1 import evaluate, health, moves

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(moves.router)
api_router.include_router(evaluate.router)
