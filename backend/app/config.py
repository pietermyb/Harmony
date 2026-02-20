"""Platform-level settings via pydantic-settings. Vault config lives in the DB."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    DATABASE_URL: str = "postgresql+asyncpg://vault:vault@db:5432/knowledgevault"
    POSTGRES_USER: str = "vault"
    POSTGRES_PASSWORD: str = "vault"
    POSTGRES_DB: str = "knowledgevault"

    # AI provider config is managed via the API (GET/PUT /api/providers/{slot})

    # mem0 memory layer (feature flag only)
    MEM0_ENABLED: bool = False

    REPO_CACHE_DIR: str = "/data/repo-cache"
    CHUNK_MAX_TOKENS: int = 512

    AUTO_SEED_VAULTS: bool = True

    BACKEND_HOST_PORT: int = 8001

    CORS_ORIGINS: str = "http://localhost:3001,http://localhost:3000"
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"


settings = Settings()
