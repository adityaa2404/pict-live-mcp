import os
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    # PICT Live URL
    pict_live_base_url: str = Field(default="https://pict.live", alias="PICT_LIVE_BASE_URL")

    # Browser Pool Configuration
    headless: bool = Field(default=True, alias="HEADLESS")
    browser_timeout_ms: int = Field(default=30000, alias="BROWSER_TIMEOUT_MS")
    max_concurrent_tabs: int = Field(default=10, alias="MAX_CONCURRENT_TABS")

    # Redis Cache Configuration
    redis_host: str = Field(default="localhost", alias="REDIS_HOST")
    redis_port: int = Field(default=6379, alias="REDIS_PORT")
    redis_db: int = Field(default=0, alias="REDIS_DB")
    cache_ttl_seconds: int = Field(default=3600, alias="CACHE_TTL_SECONDS")

    # Gemini AI Key
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")

    # Logging
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")


settings = Settings()
