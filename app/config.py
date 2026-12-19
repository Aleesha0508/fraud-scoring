
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    api_key: str

    redis_url: str = "redis://localhost:6379/0"
    redis_ttl_seconds: int = 604800
    redis_key_prefix: str = "vel"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
