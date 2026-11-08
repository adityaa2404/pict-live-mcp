from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    _project_root = Path(__file__).resolve().parents[2]
    model_config = SettingsConfigDict(
        env_file=_project_root / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    pict_live_base_url: str = Field(default="https://www.pict.live", alias="PICT_LIVE_BASE_URL")
    headless: bool = Field(default=True, alias="HEADLESS")
    browser_timeout_ms: int = Field(default=30000, alias="BROWSER_TIMEOUT_MS")
    max_concurrent_tabs: int = Field(default=5, alias="MAX_CONCURRENT_TABS")
    crawl_concurrency: int = Field(default=2, alias="CRAWL_CONCURRENCY")
    crawl_user_agent: str = Field(
        default="PICTLiveMCPBot/1.0",
        alias="CRAWL_USER_AGENT",
    )
    crawl_min_host_delay_seconds: float = Field(
        default=0.5,
        alias="CRAWL_MIN_HOST_DELAY_SECONDS",
    )
    crawl_robots_cache_seconds: int = Field(
        default=86400,
        alias="CRAWL_ROBOTS_CACHE_SECONDS",
    )
    crawl_http_first_enabled: bool = Field(default=True, alias="CRAWL_HTTP_FIRST_ENABLED")
    crawl_max_retries: int = Field(default=3, alias="CRAWL_MAX_RETRIES")
    crawl_retry_backoff_seconds: float = Field(default=0.5, alias="CRAWL_RETRY_BACKOFF_SECONDS")
    crawl_retry_max_delay_seconds: float = Field(default=30.0, alias="CRAWL_RETRY_MAX_DELAY_SECONDS")
    crawl_static_min_text_chars: int = Field(default=80, alias="CRAWL_STATIC_MIN_TEXT_CHARS")
    agent_max_pages: int = Field(default=25, alias="AGENT_MAX_PAGES")
    pict_agent_max_pages: int = Field(default=1000, alias="PICT_AGENT_MAX_PAGES")
    crawl_batch_size: int = Field(default=10, alias="CRAWL_BATCH_SIZE")
    llm_fallback_max_pages: int = Field(default=10, alias="LLM_FALLBACK_MAX_PAGES")
    coverage_retry_limit: int = Field(default=1, alias="COVERAGE_RETRY_LIMIT")
    site_cache_ttl_seconds: int = Field(default=3600, alias="SITE_CACHE_TTL_SECONDS")
    langgraph_checkpoint_db: str = Field(
        default="data/checkpoints/langgraph.sqlite3",
        alias="LANGGRAPH_CHECKPOINT_DB",
    )

    placed27_base_url: str = Field(
        default="https://placed-27.pages.dev",
        alias="PLACED27_BASE_URL",
    )
    local_llm_enabled: bool = Field(default=True, alias="LOCAL_LLM_ENABLED")
    local_llm_enrichment_enabled: bool = Field(
        default=False,
        alias="LOCAL_LLM_ENRICHMENT_ENABLED",
    )
    ollama_base_url: str = Field(
        default="http://127.0.0.1:11434",
        alias="OLLAMA_BASE_URL",
    )
    ollama_model: str = Field(default="qwen3.5:0.8b", alias="OLLAMA_MODEL")
    ollama_num_ctx: int = Field(default=4096, alias="OLLAMA_NUM_CTX")

    redis_host: str = Field(default="localhost", alias="REDIS_HOST")
    redis_port: int = Field(default=6379, alias="REDIS_PORT")
    redis_db: int = Field(default=0, alias="REDIS_DB")
    cache_ttl_seconds: int = Field(default=900, alias="CACHE_TTL_SECONDS")
    cache_stale_ttl_seconds: int = Field(default=3600, alias="CACHE_STALE_TTL_SECONDS")
    page_cache_ttl_seconds: int = Field(default=900, alias="PAGE_CACHE_TTL_SECONDS")
    query_cache_ttl_seconds: int = Field(default=600, alias="QUERY_CACHE_TTL_SECONDS")
    refresh_lock_seconds: int = Field(default=120, alias="REFRESH_LOCK_SECONDS")
    redis_retry_seconds: int = Field(default=10, alias="REDIS_RETRY_SECONDS")

    # Optional durable source registry.  Set this to a dedicated Upstash Redis
    # TLS URL (rediss://...) or a separate local Redis URL.  It must not point
    # at an eviction-enabled cache database.
    index_redis_url: str | None = Field(default=None, alias="INDEX_REDIS_URL")
    index_key_prefix: str = Field(default="pict-index:v1", alias="INDEX_KEY_PREFIX")
    index_search_name: str = Field(default="pict_source_pages_v1", alias="INDEX_SEARCH_NAME")
    index_search_enabled: bool = Field(default=False, alias="INDEX_SEARCH_ENABLED")
    # Durable shared crawl queue and processing leases. Configure a dedicated
    # Redis/Upstash database with eviction disabled.
    crawl_redis_url: str | None = Field(default=None, alias="CRAWL_REDIS_URL")
    # TTL cache database. This may use an eviction policy and must not be the
    # same database as the durable frontier.
    cache_redis_url: str | None = Field(default=None, alias="CACHE_REDIS_URL")
    crawl_key_prefix: str = Field(default="pict-crawl:v1", alias="CRAWL_KEY_PREFIX")
    crawl_lease_seconds: int = Field(default=300, alias="CRAWL_LEASE_SECONDS")
    source_revisit_seconds: int = Field(default=86400, alias="SOURCE_REVISIT_SECONDS")

    log_level: str = Field(default="INFO", alias="LOG_LEVEL")


settings = Settings()
