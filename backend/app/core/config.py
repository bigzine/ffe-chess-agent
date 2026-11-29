"""Configuration de l'application, lue depuis les variables d'environnement."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "ffe-chess-agent-api"
    app_version: str = "0.2.0"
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

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
