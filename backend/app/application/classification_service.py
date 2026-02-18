"""LLM + heuristic document classification service."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

import openai

logger = logging.getLogger(__name__)

CONTENT_TYPE_BY_EXT: dict[str, str] = {
    ".md": "documentation",
    ".adoc": "documentation",
    ".html": "documentation",
    ".htm": "documentation",
    ".pdf": "document",
    ".docx": "document",
    ".doc": "document",
    ".txt": "text",
    ".csv": "data",
    ".xlsx": "data",
    ".pptx": "presentation",
}

_CONTENT_TYPE_KEYWORDS: list[tuple[list[str], str]] = [
    (["api", "reference", "endpoint", "swagger", "openapi"], "api-reference"),
    (["tutorial", "how to", "howto", "step-by-step", "walkthrough"], "tutorial"),
    (["guide", "handbook", "manual"], "guide"),
    (["overview", "introduction", "intro", "getting started", "about"], "overview"),
    (["release", "changelog", "change log", "what's new", "migration"], "release-notes"),
    (["spec", "specification", "rfc", "requirement"], "specification"),
]


@dataclass
class ClassificationResult:
    product: str = ""
    capability: str = ""
    platform: str = ""
    content_type: str = ""
    source: str = "heuristic"
    confidence: float = field(default=0.5)


class ClassificationService:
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

    async def classify_document(
        self,
        title: str,
        content_snippet: str = "",
        file_path: str = "",
        known_products: list[str] | None = None,
        known_capabilities: list[str] | None = None,
    ) -> ClassificationResult:
        try:
            result = await self._classify_with_llm(
                title, content_snippet, known_products or [], known_capabilities or []
            )
            if result and (result.product or result.capability or result.content_type):
                return result
        except Exception:
            logger.warning("LLM classification failed, using heuristics", exc_info=True)

        return self._classify_with_heuristics(title, file_path)

    async def _classify_with_llm(
        self,
        title: str,
        content: str,
        known_products: list[str],
        known_capabilities: list[str],
    ) -> ClassificationResult | None:
        products_hint = ""
        if known_products:
            products_hint = (
                f"\nKnown products in this system (use one if applicable): "
                f"{', '.join(known_products[:20])}"
            )
        caps_hint = ""
        if known_capabilities:
            caps_hint = (
                f"\nKnown capabilities (use one if applicable): "
                f"{', '.join(known_capabilities[:20])}"
            )

        prompt = (
            "Analyze this document and classify it. "
            "Return ONLY a JSON object with these fields:\n"
            '- "product": the product/system/project name this document covers (or "")\n'
            '- "capability": the specific feature, module, or topic covered (or "")\n'
            '- "platform": target platform such as "web", "mobile", "iOS", "Android", '
            '"backend", "cloud" (or "")\n'
            '- "content_type": one of "guide", "api-reference", "tutorial", "overview", '
            '"release-notes", "specification", "data", "presentation", "documentation", "other"\n'
            f"{products_hint}{caps_hint}\n\n"
            f"Document title: {title}\n"
        )
        if content:
            prompt += f"Content excerpt:\n{content[:800]}\n"
        prompt += "\nRespond with ONLY the JSON object:"

        response = await self._client.chat.completions.create(
            model=self._deployment,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=200,
            temperature=0.1,
        )

        raw = (response.choices[0].message.content or "").strip()
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if not match:
            return None

        data = json.loads(match.group())
        return ClassificationResult(
            product=str(data.get("product", "") or ""),
            capability=str(data.get("capability", "") or ""),
            platform=str(data.get("platform", "") or ""),
            content_type=str(data.get("content_type", "") or ""),
            source="llm",
            confidence=0.9,
        )

    def _classify_with_heuristics(
        self, title: str, file_path: str = ""
    ) -> ClassificationResult:
        content_type = ""

        if file_path:
            ext = Path(file_path).suffix.lower()
            content_type = CONTENT_TYPE_BY_EXT.get(ext, "")

        if not content_type:
            title_lower = title.lower()
            for keywords, ct in _CONTENT_TYPE_KEYWORDS:
                if any(kw in title_lower for kw in keywords):
                    content_type = ct
                    break

        return ClassificationResult(
            content_type=content_type or "document",
            source="heuristic",
            confidence=0.4,
        )
