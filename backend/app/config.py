from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configurazione applicativa caricata da variabili d'ambiente o file .env."""

    database_url: str = (
        "postgresql+psycopg://pitchpulse_user:pitchpulse_secret@localhost:5432/pitchpulse"
    )
    jwt_secret: str = "dev-secret-change-me"
    telegram_bot_token: str = ""
    frontend_origin: str = "http://localhost:5173"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
