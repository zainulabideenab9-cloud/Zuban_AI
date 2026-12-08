"""Environment-based application configuration; no credentials are embedded."""
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or an optional .env."""
    app_name: str = "Zuban AI"
    environment: str = "development"
    log_level: str = "INFO"
    whatsapp_verify_token: str | None = Field(default=None, repr=False)
    whatsapp_app_secret: str | None = Field(default=None, repr=False)
    whatsapp_access_token: str | None = Field(default=None, repr=False)
    whatsapp_phone_number_id: str | None = None
    whatsapp_business_account_id: str | None = None
    whatsapp_graph_api_version: str = Field(default="v27.0", pattern=r"^v\d+\.\d+$")
    whatsapp_api_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    whatsapp_max_retries: int = Field(default=1, ge=0, le=5)
    whatsapp_retry_base_seconds: float = Field(default=0.5, ge=0, le=10)
    whatsapp_allow_unsigned_webhooks: bool = True
    whatsapp_webhook_max_body_bytes: int = Field(default=1_048_576, gt=0, le=10_485_760)
    whatsapp_dedupe_lease_seconds: int = Field(default=300, ge=30, le=3600)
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
