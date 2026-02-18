"""Azure OpenAI embeddings via BackbaseGPT Model Proxy."""

from __future__ import annotations

import logging

import openai
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

logger = logging.getLogger(__name__)

BATCH_CHUNK_SIZE = 50  # Reduced for better memory management

_RETRY_DECORATOR = retry(
    retry=retry_if_exception_type(
        (openai.RateLimitError, openai.APIConnectionError, openai.APITimeoutError)
    ),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    stop=stop_after_attempt(4),
    reraise=True,
)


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

    @_RETRY_DECORATOR
    async def embed_text(self, text: str) -> list[float]:
        response = await self._client.embeddings.create(
            input=[text], model=self._deployment
        )
        return response.data[0].embedding

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        all_embeddings: list[list[float]] = []
        for i in range(0, len(texts), BATCH_CHUNK_SIZE):
            chunk = texts[i : i + BATCH_CHUNK_SIZE]
            embeddings = await self._embed_chunk(chunk)
            all_embeddings.extend(embeddings)
        return all_embeddings

    @_RETRY_DECORATOR
    async def _embed_chunk(self, texts: list[str]) -> list[list[float]]:
        response = await self._client.embeddings.create(
            input=texts, model=self._deployment
        )
        return [d.embedding for d in response.data]
