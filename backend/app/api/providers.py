"""AI Provider management REST API — CRUD, model discovery, connection testing."""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.application.ai_provider_service import AIProviderService
from app.domain.entities import AIProviderConfig, ProviderSlot, ProviderType

from .dependencies import get_ai_provider_service

router = APIRouter(prefix="/providers")

_VALID_SLOTS = {s.value for s in ProviderSlot}


def _validate_slot(slot: str) -> ProviderSlot:
    if slot not in _VALID_SLOTS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid slot '{slot}'. Must be one of: {', '.join(_VALID_SLOTS)}",
        )
    return ProviderSlot(slot)


def _mask_key(key: str | None) -> str | None:
    if not key:
        return None
    if len(key) <= 8:
        return "***"
    return key[:3] + "***" + key[-3:]


# -- Request / response models --


class ProviderConfigRequest(BaseModel):
    provider_type: str
    api_base: str = ""
    api_key: str | None = None
    model: str = ""
    embedding_dim: int | None = None


class ProviderConfigResponse(BaseModel):
    slot: str
    provider_type: str
    api_base: str
    api_key: str | None = None
    model: str
    embedding_dim: int | None = None
    enabled: bool


class ModelInfoResponse(BaseModel):
    id: str
    name: str
    context_length: int | None = None
    is_free: bool = False
    capabilities: list[str] = []


class ModelListResponse(BaseModel):
    provider: str
    models: list[ModelInfoResponse]


class TestResultResponse(BaseModel):
    success: bool
    message: str
    latency_ms: float | None = None


def _config_to_response(cfg: AIProviderConfig) -> ProviderConfigResponse:
    return ProviderConfigResponse(
        slot=cfg.slot.value,
        provider_type=cfg.provider_type.value,
        api_base=cfg.api_base,
        api_key=_mask_key(cfg.api_key),
        model=cfg.model,
        embedding_dim=cfg.embedding_dim,
        enabled=cfg.enabled,
    )


# -- Endpoints --


@router.get("", response_model=list[ProviderConfigResponse])
async def list_providers(
    service: AIProviderService = Depends(get_ai_provider_service),
):
    configs = await service.list_configs()
    return [_config_to_response(c) for c in configs]


@router.get("/{slot}", response_model=ProviderConfigResponse)
async def get_provider(
    slot: str,
    service: AIProviderService = Depends(get_ai_provider_service),
):
    ps = _validate_slot(slot)
    cfg = await service.get_config(ps)
    if not cfg:
        raise HTTPException(status_code=404, detail=f"Provider slot '{slot}' not configured")
    return _config_to_response(cfg)


@router.put("/{slot}", response_model=ProviderConfigResponse)
async def save_provider(
    slot: str,
    body: ProviderConfigRequest,
    service: AIProviderService = Depends(get_ai_provider_service),
):
    ps = _validate_slot(slot)
    try:
        pt = ProviderType(body.provider_type)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid provider_type '{body.provider_type}'. Must be one of: {', '.join(t.value for t in ProviderType)}",
        )

    config = AIProviderConfig(
        slot=ps,
        provider_type=pt,
        api_base=body.api_base,
        api_key=body.api_key,
        model=body.model,
        embedding_dim=body.embedding_dim,
    )
    try:
        saved = await service.save_config(config)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _config_to_response(saved)


@router.delete("/{slot}", status_code=204)
async def delete_provider(
    slot: str,
    service: AIProviderService = Depends(get_ai_provider_service),
):
    ps = _validate_slot(slot)
    await service.delete_config(ps)


@router.get("/{slot}/models", response_model=ModelListResponse)
async def list_models(
    slot: str,
    free_only: bool = Query(False),
    service: AIProviderService = Depends(get_ai_provider_service),
):
    ps = _validate_slot(slot)
    cfg = await service.get_config(ps)
    if not cfg:
        raise HTTPException(status_code=404, detail=f"Provider slot '{slot}' not configured")

    from app.adapters.ai.factory import create_ai_provider, create_embedding_provider

    provider = (
        create_embedding_provider(cfg)
        if ps == ProviderSlot.EMBEDDING
        else create_ai_provider(cfg)
    )

    if free_only:
        import inspect

        sig = inspect.signature(provider.list_models)
        if "free_only" in sig.parameters:
            models = await provider.list_models(free_only=True)  # type: ignore[call-arg]
        else:
            models = [m for m in await provider.list_models() if m.is_free]
    else:
        models = await provider.list_models()

    return ModelListResponse(
        provider=cfg.provider_type.value,
        models=[
            ModelInfoResponse(
                id=m.id,
                name=m.name,
                context_length=m.context_length,
                is_free=m.is_free,
                capabilities=m.capabilities,
            )
            for m in models
        ],
    )


@router.post("/{slot}/test", response_model=TestResultResponse)
async def test_provider(
    slot: str,
    service: AIProviderService = Depends(get_ai_provider_service),
):
    ps = _validate_slot(slot)
    cfg = await service.get_config(ps)
    if not cfg:
        raise HTTPException(status_code=404, detail=f"Provider slot '{slot}' not configured")

    from app.adapters.ai.factory import create_ai_provider, create_embedding_provider

    start = time.monotonic()
    try:
        if ps == ProviderSlot.EMBEDDING:
            emb_provider = create_embedding_provider(cfg)
            await emb_provider.embed_text("test connection")
        else:
            ai_prov = create_ai_provider(cfg)
            await ai_prov.chat_completion(
                [{"role": "user", "content": "Say 'ok'"}],
                max_tokens=5,
            )
        elapsed = (time.monotonic() - start) * 1000
        return TestResultResponse(success=True, message="Connection successful", latency_ms=round(elapsed, 1))
    except Exception as e:
        elapsed = (time.monotonic() - start) * 1000
        return TestResultResponse(success=False, message=str(e), latency_ms=round(elapsed, 1))
