"""Unit tests for AzureOpenAIEmbedder — mock AzureOpenAI client."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.adapters.embeddings.azure_openai_embedder import (
    BATCH_CHUNK_SIZE,
    AzureOpenAIEmbedder,
)


def _make_embedding_response(vectors: list[list[float]]):
    """Build a mock response object matching openai's embedding response shape."""
    resp = MagicMock()
    data = []
    for v in vectors:
        item = MagicMock()
        item.embedding = v
        data.append(item)
    resp.data = data
    return resp


@pytest.fixture
def embedder():
    with patch("openai.AsyncAzureOpenAI"):
        emb = AzureOpenAIEmbedder(
            endpoint="https://test.openai.azure.com",
            api_key="test-key",
            api_version="2023-05-15",
            deployment="text-embedding-3-small",
        )
    return emb


class TestEmbedText:
    @pytest.mark.asyncio
    async def test_returns_embedding(self, embedder):
        expected = [0.1, 0.2, 0.3]
        embedder._client.embeddings.create = AsyncMock(
            return_value=_make_embedding_response([expected])
        )

        result = await embedder.embed_text("hello world")

        assert result == expected
        embedder._client.embeddings.create.assert_awaited_once_with(
            input=["hello world"], model="text-embedding-3-small"
        )

    @pytest.mark.asyncio
    async def test_retries_on_rate_limit(self, embedder):
        import openai

        expected = [0.5, 0.6]
        mock_resp = MagicMock()
        mock_resp.status_code = 429
        mock_resp.headers = {}

        embedder._client.embeddings.create = AsyncMock(
            side_effect=[
                openai.RateLimitError(
                    message="rate limit",
                    response=mock_resp,
                    body=None,
                ),
                _make_embedding_response([expected]),
            ]
        )

        result = await embedder.embed_text("test")
        assert result == expected
        assert embedder._client.embeddings.create.await_count == 2


class TestEmbedBatch:
    @pytest.mark.asyncio
    async def test_empty_input(self, embedder):
        result = await embedder.embed_batch([])
        assert result == []

    @pytest.mark.asyncio
    async def test_single_batch(self, embedder):
        vecs = [[0.1, 0.2], [0.3, 0.4], [0.5, 0.6]]
        embedder._client.embeddings.create = AsyncMock(
            return_value=_make_embedding_response(vecs)
        )

        result = await embedder.embed_batch(["a", "b", "c"])
        assert result == vecs
        embedder._client.embeddings.create.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_multiple_batches(self, embedder):
        batch1 = [[float(i)] for i in range(BATCH_CHUNK_SIZE)]
        batch2 = [[99.0], [100.0]]

        embedder._client.embeddings.create = AsyncMock(
            side_effect=[
                _make_embedding_response(batch1),
                _make_embedding_response(batch2),
            ]
        )

        texts = [f"text-{i}" for i in range(BATCH_CHUNK_SIZE + 2)]
        result = await embedder.embed_batch(texts)

        assert len(result) == BATCH_CHUNK_SIZE + 2
        assert embedder._client.embeddings.create.await_count == 2

    @pytest.mark.asyncio
    async def test_retries_on_connection_error(self, embedder):
        import openai

        vecs = [[0.1]]
        embedder._client.embeddings.create = AsyncMock(
            side_effect=[
                openai.APIConnectionError(request=MagicMock()),
                _make_embedding_response(vecs),
            ]
        )

        result = await embedder.embed_batch(["test"])
        assert result == vecs
        assert embedder._client.embeddings.create.await_count == 2
