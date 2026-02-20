"""Ollama provider — local REST API for embeddings and chat."""

from __future__ import annotations

import logging

import httpx

from .protocols import ModelInfo, StatusCallback

logger = logging.getLogger(__name__)

_BATCH_CHUNK_SIZE = 50
_DEFAULT_BASE = "http://localhost:11434"


class OllamaProvider:
    """Ollama local inference server."""

    def __init__(
        self,
        base_url: str = _DEFAULT_BASE,
        model: str = "",
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model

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
        async with httpx.AsyncClient(timeout=120) as http:
            for i in range(0, len(texts), _BATCH_CHUNK_SIZE):
                chunk = texts[i : i + _BATCH_CHUNK_SIZE]
                resp = await http.post(
                    f"{self._base_url}/api/embed",
                    json={"model": self._model, "input": chunk},
                )
                resp.raise_for_status()
                data = resp.json()
                all_embeddings.extend(data.get("embeddings", []))
                if status_callback:
                    await status_callback(
                        f"Embedded {min(i + _BATCH_CHUNK_SIZE, len(texts))}/{len(texts)}"
                    )
        return all_embeddings

    # -- AIProvider --

    async def chat_completion(self, messages: list[dict], **kwargs) -> str:
        async with httpx.AsyncClient(timeout=120) as http:
            resp = await http.post(
                f"{self._base_url}/api/chat",
                json={
                    "model": self._model,
                    "messages": messages,
                    "stream": False,
                    **kwargs,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return data.get("message", {}).get("content", "")

    # -- Model discovery --

    async def list_models(self) -> list[ModelInfo]:
        try:
            async with httpx.AsyncClient(timeout=15) as http:
                resp = await http.get(f"{self._base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()

            return [
                ModelInfo(
                    id=m["name"],
                    name=m["name"],
                    is_free=True,
                    capabilities=["chat", "embedding"],
                )
                for m in data.get("models", [])
            ]
        except Exception:
            logger.warning("Failed to list Ollama models", exc_info=True)
            return []
