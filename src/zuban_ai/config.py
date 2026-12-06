"""Environment-based application configuration; no credentials are embedded."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or an optional .env."""
    app_name: str = "Zuban AI"
    environment: str = "development"
    log_level: str = "INFO"
    whatsapp_verify_token: str | None = None
    whatsapp_app_secret: str | None = None
    database_url: str = "sqlite:///./zuban_ai.db"
    conversation_session_ttl_seconds: int = 1800
    asr_provider: str = "unavailable"
    tts_provider: str = "unavailable"
    webhook_rate_limit_per_minute: int = 120
    model_registry_path: str = "data/registry/models.json"

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8",
        extra="ignore", case_sensitive=False,
    )

@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings for the current process."""
    return Settings()
