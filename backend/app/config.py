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
    AZURE_OPENAI_ENDPOINT: str = ""
    AZURE_OPENAI_API_KEY: str = ""
    AZURE_OPENAI_API_VERSION: str = "2023-05-15"
    EMBEDDING_DEPLOYMENT: str = "text-embedding-3-small"
    EMBEDDING_DIM: int = 1536
    CLASSIFICATION_DEPLOYMENT: str = "gpt-4o-mini"
    CLASSIFICATION_API_VERSION: str = "2024-12-01-preview"

    # mem0 memory layer
    MEM0_ENABLED: bool = False
    MEM0_LLM_DEPLOYMENT: str = "gpt-5"
    MEM0_LLM_API_VERSION: str = "2024-12-01-preview"
    MEM0_LLM_TEMPERATURE: float = 0.1
    MEM0_LLM_MAX_TOKENS: int = 2000

    REPO_CACHE_DIR: str = "/data/repo-cache"
    CHUNK_MAX_TOKENS: int = 512

    AUTO_SEED_VAULTS: bool = True

    BACKEND_HOST_PORT: int = 8001

    CORS_ORIGINS: str = "http://localhost:3001,http://localhost:3000"
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"


settings = Settings()
