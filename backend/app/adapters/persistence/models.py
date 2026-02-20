"""SQLAlchemy ORM models mapping domain entities to database tables."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def _utcnow():
    """Return current UTC time with timezone info."""
    return datetime.now(UTC)


class VaultModel(Base):
    __tablename__ = "vaults"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    source_type: Mapped[str] = mapped_column(String(20), default="git")
    repo_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    branch: Mapped[str] = mapped_column(String(255), default="main")
    file_extensions: Mapped[list[str]] = mapped_column(ARRAY(Text), default=[".adoc"])
    exclude_patterns: Mapped[list[str]] = mapped_column(ARRAY(Text), default=[])
    version_aware: Mapped[bool] = mapped_column(Boolean, default=False)
    metadata_extraction: Mapped[str] = mapped_column(String(50), default="none")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    docs_base_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    github_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    local_path: Mapped[str] = mapped_column(Text, default="")
    api_base_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    api_spec_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    api_auth_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    api_auth_username: Mapped[str | None] = mapped_column(Text, nullable=True)
    api_auth_password: Mapped[str | None] = mapped_column(Text, nullable=True)
    api_auth_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    api_endpoints: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)
    api_exclude_endpoints: Mapped[list[str]] = mapped_column(ARRAY(Text), default=[])
    api_timeout: Mapped[float] = mapped_column(Float, default=30.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    documents: Mapped[list[DocumentModel]] = relationship(
        back_populates="vault", cascade="all, delete-orphan"
    )
    indexing_jobs: Mapped[list[IndexingJobModel]] = relationship(
        back_populates="vault", cascade="all, delete-orphan"
    )


class DocumentModel(Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint(
            "vault_id", "file_path", "chunk_index", name="uq_vault_file_chunk"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    vault_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vaults.id"), nullable=False, index=True
    )
    source_repo: Mapped[str] = mapped_column(Text, default="")
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, default=0)
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, default={})

    product: Mapped[str] = mapped_column(String(255), default="", index=True)
    version: Mapped[str] = mapped_column(String(50), default="")
    capability: Mapped[str] = mapped_column(String(255), default="", index=True)
    platform: Mapped[str] = mapped_column(String(100), default="", index=True)
    content_type: Mapped[str] = mapped_column(String(100), default="", index=True)

    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(1536), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    vault: Mapped[VaultModel] = relationship(back_populates="documents")


class IndexingJobModel(Base):
    __tablename__ = "indexing_jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    vault_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vaults.id"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="pending")
    commit_sha: Mapped[str] = mapped_column(String(40), default="")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    documents_processed: Mapped[int] = mapped_column(Integer, default=0)
    files_total: Mapped[int] = mapped_column(Integer, default=0)
    files_processed: Mapped[int] = mapped_column(Integer, default=0)
    current_file: Mapped[str] = mapped_column(Text, default="")
    error_message: Mapped[str] = mapped_column(Text, default="")

    vault: Mapped[VaultModel] = relationship(back_populates="indexing_jobs")


class AIProviderModel(Base):
    __tablename__ = "ai_providers"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    slot: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    provider_type: Mapped[str] = mapped_column(String(20), nullable=False)
    api_base: Mapped[str] = mapped_column(Text, default="")
    api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    model: Mapped[str] = mapped_column(String(255), default="")
    embedding_dim: Mapped[int | None] = mapped_column(Integer, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )
