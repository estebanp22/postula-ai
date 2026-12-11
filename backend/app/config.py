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
    # Fuentes que no se consultan nunca, p. ej. ["magneto"].
    sources_off: list[str] = []
    # Búsqueda automática en segundo plano cada N horas (0 la apaga).
    auto_sync_hours: float = 6.0
    # Empresas nuevas que se agregan solas por búsqueda al detectar su tablero ATS.
    auto_companies_per_sync: int = 30
    # Jooble (opcional): claves gratuitas por país, p. ej. {"co": "clave", "es": "clave"}.
    jooble_keys: dict[str, str] = {}
    jooble_min_interval_hours: int = 12
    # Magneto no tiene API: se lee su sitemap y pocas páginas, como mucho cada 12 h.
    magneto_min_interval_hours: int = 12
    # Alertas por correo (LinkedIn, Indeed, Computrabajo): lectura por IMAP de una etiqueta.
    # En Gmail se usa una contraseña de aplicación, nunca la contraseña normal.
    imap_host: str = "imap.gmail.com"
    imap_user: str = ""
    imap_password: str = ""
    imap_label: str = "Postula/Alertas"
    imap_days: int = 14
    imap_max_messages: int = 200

    # IA: "ollama" (local, predeterminado), "groq" (nube gratuita, opcional) u "off".
    ai_provider: str = "ollama"
    ai_timeout: float = 300.0
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:8b"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"


@lru_cache
def get_settings() -> Settings:
    return Settings()
