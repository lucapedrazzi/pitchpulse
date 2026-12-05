from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    """Configurazione applicativa caricata da variabili d'ambiente o file .env."""

    database_url: str = (
        "postgresql+psycopg://pitchpulse_user:pitchpulse_secret@localhost:5432/pitchpulse"
    )
    jwt_secret: str = "dev-secret-change-me"
    telegram_bot_token: str = ""
    google_client_id: str = ""
    frontend_origin: str = "http://localhost:5173"
    cookie_secure: bool = False
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    model_config = SettingsConfigDict(env_file=(BACKEND_ENV_FILE, ".env"), extra="ignore")


settings = Settings()
