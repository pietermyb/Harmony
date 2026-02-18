"""Composition root — Depends() factories wiring adapters to domain protocols."""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.docling.processor import DoclingProcessor
from app.adapters.embeddings.azure_openai_embedder import AzureOpenAIEmbedder
from app.adapters.git.client import GitClient
from app.adapters.memory import get_mem0_client
from app.adapters.memory.mem0_adapter import Mem0MemoryAdapter
from app.adapters.memory.noop_adapter import NoOpMemoryAdapter
from app.adapters.persistence.database import get_session
from app.adapters.persistence.document_repo import DocumentRepositoryPG
from app.adapters.persistence.indexing_job_repo import IndexingJobRepositoryPG
from app.adapters.persistence.vault_repo import VaultRepositoryPG
from app.application.classification_service import ClassificationService
from app.application.document_service import DocumentService
from app.application.file_discovery import FileDiscovery
from app.application.indexing_service import IndexingService
from app.application.knowledge_service import KnowledgeService
from app.application.memory_service import MemoryService
from app.application.search_service import SearchService
from app.application.vault_service import VaultService
from app.config import settings


def get_embedder() -> AzureOpenAIEmbedder:
    return AzureOpenAIEmbedder(
        endpoint=settings.AZURE_OPENAI_ENDPOINT,
        api_key=settings.AZURE_OPENAI_API_KEY,
        api_version=settings.AZURE_OPENAI_API_VERSION,
        deployment=settings.EMBEDDING_DEPLOYMENT,
    )


def get_git_client() -> GitClient:
    return GitClient()


def get_processor() -> DoclingProcessor:
    return DoclingProcessor(max_tokens=settings.CHUNK_MAX_TOKENS)


def get_file_discovery() -> FileDiscovery:
    return FileDiscovery()


def get_vault_repo(
    session: AsyncSession = Depends(get_session),
) -> VaultRepositoryPG:
    return VaultRepositoryPG(session)


def get_document_repo(
    session: AsyncSession = Depends(get_session),
) -> DocumentRepositoryPG:
    return DocumentRepositoryPG(session)


def get_job_repo(
    session: AsyncSession = Depends(get_session),
) -> IndexingJobRepositoryPG:
    return IndexingJobRepositoryPG(session)


def get_vault_service(
    vault_repo: VaultRepositoryPG = Depends(get_vault_repo),
    document_repo: DocumentRepositoryPG = Depends(get_document_repo),
) -> VaultService:
    return VaultService(vault_repo=vault_repo, document_repo=document_repo)


def get_search_service(
    document_repo: DocumentRepositoryPG = Depends(get_document_repo),
    embedder: AzureOpenAIEmbedder = Depends(get_embedder),
    vault_repo: VaultRepositoryPG = Depends(get_vault_repo),
) -> SearchService:
    return SearchService(
        document_repo=document_repo, embedder=embedder, vault_repo=vault_repo
    )


def get_document_service(
    document_repo: DocumentRepositoryPG = Depends(get_document_repo),
) -> DocumentService:
    return DocumentService(document_repo=document_repo)


def get_knowledge_service(
    document_repo: DocumentRepositoryPG = Depends(get_document_repo),
    embedder: AzureOpenAIEmbedder = Depends(get_embedder),
    vault_repo: VaultRepositoryPG = Depends(get_vault_repo),
) -> KnowledgeService:
    return KnowledgeService(
        document_repo=document_repo, embedder=embedder, vault_repo=vault_repo
    )


def get_classification_service() -> ClassificationService:
    return ClassificationService(
        endpoint=settings.AZURE_OPENAI_ENDPOINT,
        api_key=settings.AZURE_OPENAI_API_KEY,
        api_version=settings.CLASSIFICATION_API_VERSION,
        deployment=settings.CLASSIFICATION_DEPLOYMENT,
    )


def get_memory_service() -> MemoryService:
    client = get_mem0_client()
    if client is not None:
        adapter = Mem0MemoryAdapter(client)
    else:
        adapter = NoOpMemoryAdapter()
    return MemoryService(adapter)


def get_indexing_service(
    git: GitClient = Depends(get_git_client),
    processor: DoclingProcessor = Depends(get_processor),
    embedder: AzureOpenAIEmbedder = Depends(get_embedder),
    document_repo: DocumentRepositoryPG = Depends(get_document_repo),
    vault_repo: VaultRepositoryPG = Depends(get_vault_repo),
    job_repo: IndexingJobRepositoryPG = Depends(get_job_repo),
    file_discovery: FileDiscovery = Depends(get_file_discovery),
    classification_service: ClassificationService = Depends(get_classification_service),
) -> IndexingService:
    return IndexingService(
        git=git,
        processor=processor,
        embedder=embedder,
        document_repo=document_repo,
        vault_repo=vault_repo,
        job_repo=job_repo,
        file_discovery=file_discovery,
        repo_cache_dir=settings.REPO_CACHE_DIR,
        classification_service=classification_service,
    )
