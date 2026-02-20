"""OpenAI / Azure OpenAI provider — unified adapter with auto-detection."""

from __future__ import annotations

import logging

import openai
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from .protocols import ModelInfo, StatusCallback

logger = logging.getLogger(__name__)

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


def _is_azure(base_url: str) -> bool:
    lower = base_url.lower()
    return ".azure." in lower or "azure.com" in lower


class OpenAIProvider:
    """Handles both standard OpenAI and Azure OpenAI (auto-detected from base_url)."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
    ) -> None:
        self._model = model
        if _is_azure(base_url):
            self._client = openai.AsyncAzureOpenAI(
                azure_endpoint=base_url,
                api_key=api_key,
                api_version="2024-06-01",
            )
        else:
            self._client = openai.AsyncOpenAI(
                base_url=base_url,
                api_key=api_key,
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
            embeddings = await self._embed_chunk(chunk, status_callback)
            all_embeddings.extend(embeddings)
        return all_embeddings

    async def _embed_chunk(
        self,
        texts: list[str],
        status_callback: StatusCallback | None = None,
    ) -> list[list[float]]:
        async def _before_sleep(retry_state) -> None:
            exc = retry_state.outcome.exception()
            wait_secs = retry_state.next_action.sleep
            attempt = retry_state.attempt_number
            msg = (
                f"Rate limited — waiting {wait_secs:.0f}s before retry "
                f"{attempt}/{_MAX_RETRIES} ({type(exc).__name__})"
            )
            logger.warning("Embedding retry: %s", msg)
            if status_callback:
                await status_callback(msg)

        async for attempt in AsyncRetrying(
            retry=retry_if_exception_type(_RETRYABLE),
            wait=wait_exponential(multiplier=2, min=_WAIT_MIN, max=_WAIT_MAX),
            stop=stop_after_attempt(_MAX_RETRIES),
            before_sleep=_before_sleep,
            reraise=True,
        ):
            with attempt:
                response = await self._client.embeddings.create(
                    input=texts, model=self._model
                )
                return [d.embedding for d in response.data]

        return []  # unreachable; satisfies type checker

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

    async def list_models(self) -> list[ModelInfo]:
        try:
            models = await self._client.models.list()
            return [
                ModelInfo(
                    id=m.id,
                    name=m.id,
                    capabilities=["chat", "embedding"],
                )
                for m in models.data
            ]
        except Exception:
            logger.warning("Failed to list OpenAI models", exc_info=True)
            return []
