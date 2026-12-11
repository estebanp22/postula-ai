from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración leída de variables de entorno con prefijo POSTULA_."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="POSTULA_", extra="ignore")

    database_url: str = "postgresql+psycopg://postula:postula@localhost:5432/postula"
    jwt_secret: str = "cambia-este-secreto"
    jwt_expire_minutes: int = 60 * 24 * 7
    cors_origins: list[str] = ["http://localhost:4200", "http://localhost:8080"]
    http_timeout: float = 20.0
    http_user_agent: str = "PostulaAI/0.1"
    sync_workers: int = 6
    # Remotive pide no consultar su API con demasiada frecuencia.
    remotive_min_interval_hours: int = 6


@lru_cache
def get_settings() -> Settings:
    return Settings()
