"""Document classification API endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.adapters.persistence.document_repo import DocumentRepositoryPG
from app.application.classification_service import ClassificationService

from .dependencies import get_classification_service, get_document_repo

router = APIRouter(prefix="/classify")


class ClassifyRequest(BaseModel):
    title: str
    content: str = ""
    file_path: str = ""


class ClassifyResponse(BaseModel):
    product: str
    capability: str
    platform: str
    content_type: str
    source: str
    confidence: float


@router.post("")
async def classify_document(
    request: ClassifyRequest,
    doc_repo: DocumentRepositoryPG = Depends(get_document_repo),
    classification_service: ClassificationService = Depends(get_classification_service),
) -> ClassifyResponse:
    """Auto-classify a document using LLM + heuristic fallback."""
    facets = await doc_repo.get_facets()
    known_products = facets.get("product", [])
    known_capabilities = facets.get("capability", [])

    result = await classification_service.classify_document(
        title=request.title,
        content_snippet=request.content,
        file_path=request.file_path,
        known_products=known_products,
        known_capabilities=known_capabilities,
    )

    return ClassifyResponse(
        product=result.product,
        capability=result.capability,
        platform=result.platform,
        content_type=result.content_type,
        source=result.source,
        confidence=result.confidence,
    )
