"""Azure OpenAI embeddings via BackbaseGPT Model Proxy."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

import openai
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

logger = logging.getLogger(__name__)

BATCH_CHUNK_SIZE = 50  # Reduced for better memory management
_MAX_RETRIES = 8
_WAIT_MIN = 2
_WAIT_MAX = 90

StatusCallback = Callable[[str], Awaitable[None]]


class AzureOpenAIEmbedder:
    def __init__(
        self,
        endpoint: str,
        api_key: str,
        api_version: str,
        deployment: str,
    ) -> None:
        self._client = openai.AsyncAzureOpenAI(
            azure_endpoint=endpoint,
            api_key=api_key,
            api_version=api_version,
        )
        self._deployment = deployment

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
        for i in range(0, len(texts), BATCH_CHUNK_SIZE):
            chunk = texts[i : i + BATCH_CHUNK_SIZE]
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
            exc_name = type(exc).__name__
            msg = (
                f"Rate limited — waiting {wait_secs:.0f}s before retry "
                f"{attempt}/{_MAX_RETRIES} ({exc_name})"
            )
            logger.warning("Embedding retry: %s", msg)
            if status_callback:
                await status_callback(msg)

        async for attempt in AsyncRetrying(
            retry=retry_if_exception_type(
                (
                    openai.RateLimitError,
                    openai.APIConnectionError,
                    openai.APITimeoutError,
                    openai.InternalServerError,
                )
            ),
            wait=wait_exponential(multiplier=2, min=_WAIT_MIN, max=_WAIT_MAX),
            stop=stop_after_attempt(_MAX_RETRIES),
            before_sleep=_before_sleep,
            reraise=True,
        ):
            with attempt:
                response = await self._client.embeddings.create(
                    input=texts, model=self._deployment
                )
                return [d.embedding for d in response.data]

        return []  # unreachable; satisfies type checker
