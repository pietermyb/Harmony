"""LLM + heuristic document classification service — dynamic tag extraction."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from app.domain.entities import Tag, TagType

if TYPE_CHECKING:
    from app.adapters.ai.protocols import AIProvider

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
    tags: list[Tag] = field(default_factory=list)


class ClassificationService:
    def __init__(self, ai_provider: AIProvider | None = None) -> None:
        self._ai_provider = ai_provider

    async def classify_document(
        self,
        title: str,
        content_snippet: str = "",
        file_path: str = "",
        known_products: list[str] | None = None,
        known_capabilities: list[str] | None = None,
    ) -> ClassificationResult:
        # Always run heuristic first as baseline
        heuristic = self._classify_with_heuristics(title, file_path)

        if self._ai_provider is not None:
            try:
                llm_result = await self._classify_with_llm(
                    title,
                    content_snippet,
                    known_products or [],
                    known_capabilities or [],
                )
                if llm_result and llm_result.tags:
                    # Merge: LLM tags take precedence, add heuristic tags that don't overlap
                    llm_keys = {(t.tag_type, t.tag_value) for t in llm_result.tags}
                    for ht in heuristic.tags:
                        if (ht.tag_type, ht.tag_value) not in llm_keys:
                            llm_result.tags.append(ht)
                    return llm_result
            except Exception:
                logger.warning("LLM classification failed, using heuristics", exc_info=True)

        return heuristic

    async def _classify_with_llm(
        self,
        title: str,
        content: str,
        known_entities: list[str],
        known_topics: list[str],
    ) -> ClassificationResult | None:
        entities_hint = ""
        if known_entities:
            entities_hint = (
                f"\nKnown entities in this system (use if applicable): "
                f"{', '.join(known_entities[:20])}"
            )
        topics_hint = ""
        if known_topics:
            topics_hint = (
                f"\nKnown topics (use if applicable): "
                f"{', '.join(known_topics[:20])}"
            )

        prompt = (
            "Analyze this document and extract classification tags.\n"
            "Return ONLY a JSON object with these fields:\n"
            '- "topics": list of 1-5 subjects or themes (e.g. "Authentication", "Data Modelling")\n'
            '- "technologies": list of 0-5 technologies, tools, or languages mentioned '
            '(e.g. "Python", "Kafka")\n'
            '- "entities": list of 0-3 key named entities: organisations, products, '
            'frameworks (e.g. "AWS", "Backbase")\n'
            '- "domain": a single business/knowledge domain '
            '(e.g. "Banking", "DevOps", "Fitness") or ""\n'
            '- "content_type": one of "guide", "api-reference", "tutorial", "overview", '
            '"release-notes", "specification", "data", "presentation", "documentation", '
            '"cv", "other"\n'
            f"{entities_hint}{topics_hint}\n\n"
            f"Document title: {title}\n"
        )
        if content:
            prompt += f"Content excerpt:\n{content[:800]}\n"
        prompt += "\nRespond with ONLY the JSON object:"

        assert self._ai_provider is not None
        raw = await self._ai_provider.chat_completion(
            [{"role": "user", "content": prompt}],
            max_tokens=300,
            temperature=0.1,
        )

        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if not match:
            return None

        data = json.loads(match.group())

        tags: list[Tag] = []

        for topic in data.get("topics", []) or []:
            if topic:
                tags.append(Tag(TagType.TOPIC, str(topic), confidence=0.9, source="llm"))

        for tech in data.get("technologies", []) or []:
            if tech:
                tags.append(Tag(TagType.TECHNOLOGY, str(tech), confidence=0.9, source="llm"))

        for entity in data.get("entities", []) or []:
            if entity:
                tags.append(Tag(TagType.ENTITY, str(entity), confidence=0.9, source="llm"))

        domain = str(data.get("domain", "") or "")
        if domain:
            tags.append(Tag(TagType.DOMAIN, domain, confidence=0.9, source="llm"))

        ct = str(data.get("content_type", "") or "")
        if ct:
            tags.append(Tag(TagType.CONTENT_TYPE, ct, confidence=0.9, source="llm"))

        # Derive legacy fields from tags for backward compatibility
        first_entity = next((t.tag_value for t in tags if t.tag_type == TagType.ENTITY), "")
        first_domain = next((t.tag_value for t in tags if t.tag_type == TagType.DOMAIN), "")
        first_topic = next((t.tag_value for t in tags if t.tag_type == TagType.TOPIC), "")
        first_tech = next((t.tag_value for t in tags if t.tag_type == TagType.TECHNOLOGY), "")

        return ClassificationResult(
            product=first_entity or first_domain,
            capability=first_topic,
            platform=first_tech,
            content_type=ct,
            source="llm",
            confidence=0.9,
            tags=tags,
        )

    def _classify_with_heuristics(
        self, title: str, file_path: str = ""
    ) -> ClassificationResult:
        content_type = ""
        tags: list[Tag] = []

        if file_path:
            ext = Path(file_path).suffix.lower()
            content_type = CONTENT_TYPE_BY_EXT.get(ext, "")

        if not content_type:
            title_lower = title.lower()
            for keywords, ct in _CONTENT_TYPE_KEYWORDS:
                if any(kw in title_lower for kw in keywords):
                    content_type = ct
                    break

        content_type = content_type or "document"
        tags.append(Tag(TagType.CONTENT_TYPE, content_type, confidence=0.4, source="heuristic"))

        # Extract a topic tag from the document title
        stem = Path(title).stem if "." in title else title
        topic = re.sub(r"[_\-]+", " ", stem).strip()
        if topic and len(topic) > 2:
            tags.append(Tag(TagType.TOPIC, topic.title(), confidence=0.4, source="heuristic"))

        return ClassificationResult(
            content_type=content_type,
            source="heuristic",
            confidence=0.4,
            tags=tags,
        )
