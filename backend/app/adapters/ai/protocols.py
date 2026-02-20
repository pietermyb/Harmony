"""Provider protocols and shared data types for the AI adapter layer."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

StatusCallback = Callable[[str], Awaitable[None]]


@dataclass
class ModelInfo:
    id: str
    name: str
    context_length: int | None = None
    is_free: bool = False
    capabilities: list[str] = field(default_factory=list)


@runtime_checkable
class EmbeddingProvider(Protocol):
    async def embed_text(self, text: str) -> list[float]: ...
    async def embed_batch(
        self, texts: list[str], status_callback: StatusCallback | None = None
    ) -> list[list[float]]: ...
    async def list_models(self) -> list[ModelInfo]: ...


@runtime_checkable
class AIProvider(Protocol):
    async def chat_completion(self, messages: list[dict], **kwargs) -> str: ...
    async def list_models(self) -> list[ModelInfo]: ...
