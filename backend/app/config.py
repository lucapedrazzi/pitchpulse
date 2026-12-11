from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    """Configurazione applicativa caricata da variabili d'ambiente o file .env."""

    database_url: str = (
        "postgresql+psycopg://pitchpulse_user:pitchpulse_secret@localhost:5432/pitchpulse"
    )
    jwt_secret: str = "dev-secret-change-me-in-production-32b"
    telegram_bot_token: str = ""
    google_client_id: str = ""
    frontend_origin: str = "http://localhost:5173"
    cookie_secure: bool = False
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    auto_seed_demo: bool = False

    model_config = SettingsConfigDict(env_file=(BACKEND_ENV_FILE, ".env"), extra="ignore")

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Accetta URL Postgres standard (Neon/Render) forzando il driver psycopg v3."""
        if not isinstance(value, str):
            return value
        cleaned = value.strip()
        if cleaned.startswith("postgres://"):
            return "postgresql+psycopg://" + cleaned.removeprefix("postgres://")
        if cleaned.startswith("postgresql://"):
            return "postgresql+psycopg://" + cleaned.removeprefix("postgresql://")
        return cleaned


settings = Settings()
