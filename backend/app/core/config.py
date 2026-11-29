"""Configuration de l'application, lue depuis les variables d'environnement."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "ffe-chess-agent-api"
    app_version: str = "0.1.0"
    app_env: str = "development"
    log_level: str = "info"
    # Liste séparée par des virgules, ex. "http://localhost:4200,http://127.0.0.1:4200"
    cors_origins: str = "http://localhost:4200"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
