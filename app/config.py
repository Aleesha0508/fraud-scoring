
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Database
    database_url: str = "postgresql+psycopg2://localhost:5432/fraud_scoring"

    # Temporary compatibility with the existing authentication module.
    # This will be removed when per-client API keys are implemented.
    api_key: str | None = None
    admin_api_key: str | None = None

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    redis_ttl_seconds: int = 604800
    redis_key_prefix: str = "vel"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
