"""API router aggregator."""

from fastapi import APIRouter

from .classify import router as classify_router
from .documents import router as documents_router
from .graph import router as graph_router
from .health import router as health_router
from .indexing import router as indexing_router
from .knowledge import router as knowledge_router
from .memory import router as memory_router
from .providers import router as providers_router
from .search import router as search_router
from .vaults import router as vaults_router

api_router = APIRouter(prefix="/api")

api_router.include_router(health_router, tags=["health"])
api_router.include_router(vaults_router, tags=["vaults"])
api_router.include_router(search_router, tags=["search"])
api_router.include_router(documents_router, tags=["documents"])
api_router.include_router(knowledge_router, tags=["knowledge"])
api_router.include_router(indexing_router, tags=["indexing"])
api_router.include_router(memory_router, tags=["memory"])
api_router.include_router(graph_router, tags=["graph"])
api_router.include_router(classify_router, tags=["classify"])
api_router.include_router(providers_router, tags=["providers"])
