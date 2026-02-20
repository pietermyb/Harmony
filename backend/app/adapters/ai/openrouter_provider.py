"""OpenRouter provider — OpenAI-compatible API with model metadata and free-tier filtering."""

from __future__ import annotations

import logging

import httpx
import openai
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from .protocols import ModelInfo, StatusCallback

logger = logging.getLogger(__name__)

_OPENROUTER_BASE = "https://openrouter.ai/api/v1"
_BATCH_CHUNK_SIZE = 50
_MAX_RETRIES = 8
_WAIT_MIN = 2
_WAIT_MAX = 90

_RETRYABLE = (
    openai.RateLimitError,
    openai.APIConnectionError,
    openai.APITimeoutError,
    openai.InternalServerError,
)


class OpenRouterProvider:
    """OpenRouter — OpenAI-compatible with extra model metadata."""

    def __init__(self, api_key: str, model: str) -> None:
        self._api_key = api_key
        self._model = model
        self._client = openai.AsyncOpenAI(
            base_url=_OPENROUTER_BASE,
            api_key=api_key,
            default_headers={
                "HTTP-Referer": "https://github.com/harmony-knowledge-vault",
                "X-Title": "Harmony Knowledge Vault",
            },
        )

    # -- EmbeddingProvider --

    async def embed_text(self, text: str) -> list[float]:
        result = await self.embed_batch([text])
        return result[0]

    async def embed_batch(
        self,
        texts: list[str],
        status_callback: StatusCallback | None = None,
    ) -> list[list[float]]:
        if not texts:
            return []
        all_embeddings: list[list[float]] = []
        for i in range(0, len(texts), _BATCH_CHUNK_SIZE):
            chunk = texts[i : i + _BATCH_CHUNK_SIZE]
            async for attempt in AsyncRetrying(
                retry=retry_if_exception_type(_RETRYABLE),
                wait=wait_exponential(multiplier=2, min=_WAIT_MIN, max=_WAIT_MAX),
                stop=stop_after_attempt(_MAX_RETRIES),
                reraise=True,
            ):
                with attempt:
                    response = await self._client.embeddings.create(
                        input=chunk, model=self._model
                    )
                    all_embeddings.extend(d.embedding for d in response.data)
        return all_embeddings

    # -- AIProvider --

    async def chat_completion(self, messages: list[dict], **kwargs) -> str:
        async for attempt in AsyncRetrying(
            retry=retry_if_exception_type(_RETRYABLE),
            wait=wait_exponential(multiplier=2, min=_WAIT_MIN, max=_WAIT_MAX),
            stop=stop_after_attempt(_MAX_RETRIES),
            reraise=True,
        ):
            with attempt:
                response = await self._client.chat.completions.create(
                    model=self._model,
                    messages=messages,
                    **kwargs,
                )
                return response.choices[0].message.content or ""

        return ""  # unreachable

    # -- Model discovery --

    async def list_models(self, free_only: bool = False) -> list[ModelInfo]:
        try:
            async with httpx.AsyncClient() as http:
                resp = await http.get(
                    f"{_OPENROUTER_BASE}/models",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    timeout=30,
                )
                resp.raise_for_status()
                data = resp.json()

            models: list[ModelInfo] = []
            for m in data.get("data", []):
                pricing = m.get("pricing", {})
                is_free = (
                    str(pricing.get("prompt", "1")) == "0"
                    and str(pricing.get("completion", "1")) == "0"
                )
                if free_only and not is_free:
                    continue

                caps = []
                arch = m.get("architecture", {})
                if arch.get("modality", "").startswith("text"):
                    caps.append("chat")
                if "embedding" in m.get("id", "").lower():
                    caps.append("embedding")

                models.append(
                    ModelInfo(
                        id=m["id"],
                        name=m.get("name", m["id"]),
                        context_length=m.get("context_length"),
                        is_free=is_free,
                        capabilities=caps or ["chat"],
                    )
                )
            return models
        except Exception:
            logger.warning("Failed to list OpenRouter models", exc_info=True)
            return []
