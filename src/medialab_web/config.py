from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from medialab_web.constants import DEFAULT_APP_NAME, DEFAULT_SESSION_MAX_AGE_SECONDS


class AppConfig(BaseSettings):
    """Every field is optional at import time (CI has no .env); startup checks
    the ones that must be set."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = DEFAULT_APP_NAME
    orchestrator_url: str = "http://medialab-orchestrator:8000"
    orchestrator_api_key: str = ""
    web_password: str | None = None
    web_secret_key: str | None = None
    session_max_age_seconds: int = DEFAULT_SESSION_MAX_AGE_SECONDS
    api_host: str = "0.0.0.0"
    api_port: int = 8080
    gateway_timeout_seconds: float = 30.0
    torrent_results_per_resolution: int = 10
    log_level: str = "INFO"

    @field_validator("app_name")
    @classmethod
    def _blank_name_is_the_default(cls, value: str) -> str:
        return value.strip() or DEFAULT_APP_NAME


config = AppConfig()
