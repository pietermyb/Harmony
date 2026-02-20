"""Domain entities — pure Python dataclasses, no framework imports."""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4


def _utcnow() -> datetime:
    return datetime.now(UTC)


class SourceType(str, enum.Enum):
    GIT = "git"
    GITHUB = "github"
    UPLOAD = "upload"
    LOCAL = "local"
    MANUAL = "manual"
    API = "api"


class ApiAuthType(str, enum.Enum):
    NONE = "none"
    BASIC = "basic"
    BEARER = "bearer"


class MetadataExtraction(str, enum.Enum):
    PATH_BASED = "path_based"
    FRONTMATTER = "frontmatter"
    NONE = "none"
    AI = "ai"


class IndexingStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PAUSED = "paused"


class ProviderSlot(str, enum.Enum):
    EMBEDDING = "embedding"
    AI = "ai"


class ProviderType(str, enum.Enum):
    OPENAI = "openai"
    OPENROUTER = "openrouter"
    OLLAMA = "ollama"


@dataclass
class AIProviderConfig:
    slot: ProviderSlot
    provider_type: ProviderType
    api_base: str
    api_key: str | None = None
    model: str = ""
    embedding_dim: int | None = None
    enabled: bool = True
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=_utcnow)
    updated_at: datetime = field(default_factory=_utcnow)


@dataclass
class Vault:
    name: str
    description: str = ""
    source_type: SourceType = SourceType.GIT
    repo_url: str | None = None
    branch: str = "main"
    file_extensions: list[str] = field(default_factory=lambda: [".adoc"])
    exclude_patterns: list[str] = field(default_factory=list)
    version_aware: bool = False
    metadata_extraction: MetadataExtraction = MetadataExtraction.NONE
    enabled: bool = True
    docs_base_url: str | None = None
    github_token: str | None = None
    # Explicit local filesystem path for the repo/files cache. When set this is
    # used directly as the cache directory, decoupling it from vault.name so
    # that renames or docker-compose volume mounts never break indexing.
    local_path: str = ""
    # API source type fields
    api_base_url: str | None = None
    api_spec_url: str | None = None
    api_auth_type: ApiAuthType | None = None
    api_auth_username: str | None = None
    api_auth_password: str | None = None
    api_auth_token: str | None = None
    api_endpoints: list[str] | None = None
    api_exclude_endpoints: list[str] = field(default_factory=list)
    api_timeout: float = 30.0
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=_utcnow)
    updated_at: datetime = field(default_factory=_utcnow)


@dataclass
class Document:
    vault_id: UUID
    file_path: str
    content: str
    chunk_index: int = 0
    title: str = ""
    source_repo: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    embedding: list[float] = field(default_factory=list)
    product: str = ""
    version: str = ""
    capability: str = ""
    platform: str = ""
    content_type: str = ""
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=_utcnow)
    updated_at: datetime = field(default_factory=_utcnow)


class TagType(str, enum.Enum):
    TOPIC = "topic"
    TECHNOLOGY = "technology"
    ENTITY = "entity"
    DOMAIN = "domain"
    CONTENT_TYPE = "content_type"


@dataclass
class Tag:
    tag_type: str
    tag_value: str
    confidence: float = 0.5
    source: str = "heuristic"


@dataclass
class IndexingJob:
    vault_id: UUID
    status: IndexingStatus = IndexingStatus.PENDING
    commit_sha: str = ""
    documents_processed: int = 0
    files_total: int = 0
    files_processed: int = 0
    current_file: str = ""
    error_message: str = ""
    id: UUID = field(default_factory=uuid4)
    started_at: datetime = field(default_factory=_utcnow)
    completed_at: datetime | None = None
