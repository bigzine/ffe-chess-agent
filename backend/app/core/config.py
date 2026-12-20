"""Configuration de l'application, lue depuis les variables d'environnement."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "ffe-chess-agent-api"
    app_version: str = "0.5.0"
    app_env: str = "development"
    log_level: str = "info"
    # Liste séparée par des virgules, ex. "http://localhost:4200,http://127.0.0.1:4200"
    cors_origins: str = "http://localhost:4200"

    # --- Lichess Opening Explorer ---
    lichess_explorer_url: str = "https://explorer.lichess.ovh"
    # Jeton optionnel : nécessaire pour la base "lichess" (parties amateurs).
    # La base "masters" reste accessible sans authentification.
    lichess_api_token: str | None = None
    lichess_timeout_seconds: float = 5.0
    # Durée de vie du cache mémoire des réponses (limite le nombre d'appels)
    lichess_cache_ttl_seconds: int = 3600
    # Délai minimal entre deux requêtes sortantes (Lichess demande des requêtes séquentielles)
    lichess_min_interval_seconds: float = 0.5
    # Pause imposée après un HTTP 429 (Lichess recommande d'attendre une minute)
    lichess_rate_limit_cooldown_seconds: int = 60

    # --- Stockfish ---
    stockfish_path: str = "/usr/games/stockfish"
    stockfish_depth: int = 15
    stockfish_max_depth: int = 25
    stockfish_threads: int = 2
    stockfish_hash_mb: int = 64

    # --- Milvus (base vectorielle) ---
    milvus_uri: str = "http://localhost:19530"
    milvus_token: str | None = None
    milvus_collection: str = "wikichess_openings"
    milvus_timeout_seconds: float = 10.0

    # --- Embeddings (sentence-transformers) ---
    embedding_model: str = "Qwen/Qwen3-Embedding-0.6B"
    embedding_device: str = "cpu"
    # float32 (référence) ou bfloat16 (2x moins de mémoire, qualité quasi identique)
    embedding_dtype: Literal["float32", "bfloat16", "float16"] = "float32"
    # Chargement du modèle au démarrage (en arrière-plan) pour éviter une 1re requête lente
    embedding_preload: bool = False
    embedding_batch_size: int = 8

    # --- Recherche vectorielle ---
    vector_search_default_top_k: int = 5
    # Score cosinus minimal pour qu'un passage soit jugé pertinent. Calibré sur le jeu de données :
    # requêtes hors sujet <= 0,29 ; requêtes courtes pertinentes en français >= 0,32.
    vector_search_min_score: float = 0.30

    # --- Agent (LLM Claude) ---
    # La clé est lue par le SDK Anthropic depuis ANTHROPIC_API_KEY (jamais écrite dans le code)
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-5-5"
    # Effort de raisonnement : low suffit pour un coach conversationnel (plus rapide, moins cher)
    anthropic_effort: Literal["low", "medium", "high", "xhigh", "max"] = "low"
    anthropic_max_tokens: int = 16000
    anthropic_timeout_seconds: float = 60.0
    agent_max_tool_rounds: int = 4
    agent_history_turns: int = 6
    agent_engine_depth: int = 14

    # --- YouTube Data API v3 ---
    youtube_api_key: str | None = None
    youtube_timeout_seconds: float = 5.0
    youtube_default_limit: int = 5
    # En dessous de ce nombre de vidéos françaises pertinentes, on complète en anglais
    youtube_min_results: int = 3
    # 100 recherches par jour seulement : on garde les résultats une semaine
    youtube_cache_ttl_days: int = 7
    youtube_min_views: int = 1000
    youtube_min_duration_seconds: int = 180  # écarte les Shorts
    youtube_max_duration_seconds: int = 5400
    agent_max_videos: int = 3

    # --- MongoDB (historique des conversations) ---
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "ffe_chess_agent"
    mongo_timeout_ms: int = 3000

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
