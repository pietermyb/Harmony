"""Docling document processor — AsciiDoc-focused with HybridChunker."""

from __future__ import annotations

import logging
import os
import re
import subprocess
import tempfile
from pathlib import Path

from docling.document_converter import DocumentConverter
from docling_core.transforms.chunker.hybrid_chunker import HybridChunker

from app.domain.value_objects import Chunk

logger = logging.getLogger(__name__)

_ADOC_ATTRIBUTE_RE = re.compile(r"^:[a-zA-Z_][\w-]*:.*$", re.MULTILINE)
_ADOC_IFDEF_RE = re.compile(r"^(?:ifdef|ifndef|ifeval|endif)::.*$", re.MULTILINE)
_ADOC_INCLUDE_RE = re.compile(r"^include::(.+?)\[.*\]$", re.MULTILINE)

SUPPORTED_SUFFIXES = {
    ".adoc", ".html", ".htm", ".md", ".pdf",
    ".txt", ".docx", ".doc", ".csv", ".pptx", ".xlsx",
}


class DoclingProcessor:
    def __init__(self, max_tokens: int = 512) -> None:
        self._converter = DocumentConverter()
        self._max_tokens = max_tokens

    def process_file(self, file_path: str) -> list[Chunk]:
        try:
            path = Path(file_path)

            if path.suffix not in SUPPORTED_SUFFIXES:
                logger.debug("Unsupported format, skipping: %s", file_path)
                return []

            actual_path = file_path
            if path.suffix == ".adoc":
                actual_path = self._prepare_adoc(file_path)

            result = self._converter.convert(actual_path)
            doc = result.document

            chunker = HybridChunker(max_tokens=self._max_tokens)
            chunks = list(chunker.chunk(doc))

            return [
                Chunk(
                    text=chunk.text,
                    index=i,
                    heading=getattr(chunk, "heading", "") or "",
                    metadata={"source": file_path},
                )
                for i, chunk in enumerate(chunks)
            ]

        except Exception:
            logger.exception("Failed to process %s", file_path)
            return []

    def _prepare_adoc(self, adoc_path: str) -> str:
        """Pre-process AsciiDoc: resolve includes, strip directives, convert to HTML."""
        content = Path(adoc_path).read_text(encoding="utf-8", errors="replace")
        base_dir = str(Path(adoc_path).parent)

        content = self._resolve_includes(content, base_dir, depth=0)
        content = self._strip_adoc_directives(content)

        cleaned = tempfile.NamedTemporaryFile(
            suffix=".adoc", delete=False, mode="w", encoding="utf-8"
        )
        cleaned.write(content)
        cleaned.close()

        html_path = self._convert_adoc_to_html(cleaned.name)
        os.unlink(cleaned.name)
        return html_path

    def _resolve_includes(self, content: str, base_dir: str, depth: int) -> str:
        """Attempt to inline include:: directives up to 3 levels deep."""
        if depth > 3:
            return content

        def _replace(match: re.Match) -> str:
            rel_path = match.group(1).strip()
            for prefix in ("{partialsdir}/", "{includedir}/"):
                rel_path = rel_path.replace(prefix, "partials/")
            include_file = Path(base_dir) / rel_path
            if include_file.is_file():
                try:
                    included = include_file.read_text(
                        encoding="utf-8", errors="replace"
                    )
                    return self._resolve_includes(
                        included, str(include_file.parent), depth + 1
                    )
                except Exception:
                    logger.debug("Could not read include: %s", include_file)
            return ""

        return _ADOC_INCLUDE_RE.sub(_replace, content)

    @staticmethod
    def _strip_adoc_directives(content: str) -> str:
        """Remove :attribute: definitions and ifdef/endif conditionals."""
        content = _ADOC_ATTRIBUTE_RE.sub("", content)
        content = _ADOC_IFDEF_RE.sub("", content)
        return content

    def _convert_adoc_to_html(self, adoc_path: str) -> str:
        """Convert AsciiDoc to HTML via asciidoctor; falls back to raw file."""
        try:
            tmp = tempfile.NamedTemporaryFile(suffix=".html", delete=False)
            tmp_path = tmp.name
            tmp.close()

            subprocess.run(
                [
                    "asciidoctor",
                    "-b",
                    "html5",
                    "-a",
                    "skip-front-matter",
                    "-o",
                    tmp_path,
                    adoc_path,
                ],
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            )
            return tmp_path

        except (subprocess.CalledProcessError, FileNotFoundError):
            logger.warning(
                "asciidoctor conversion failed, feeding raw to Docling: %s",
                adoc_path,
            )
            return adoc_path
