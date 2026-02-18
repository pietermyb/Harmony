"""Docling document processor — AsciiDoc-focused with HybridChunker."""

from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path

from docling.document_converter import DocumentConverter
from docling_core.transforms.chunker.hybrid_chunker import HybridChunker

from app.domain.value_objects import Chunk

logger = logging.getLogger(__name__)


class DoclingProcessor:
    def __init__(self, max_tokens: int = 512) -> None:
        self._converter = DocumentConverter()
        self._max_tokens = max_tokens

    def process_file(self, file_path: str) -> list[Chunk]:
        try:
            path = Path(file_path)
            actual_path = file_path

            if path.suffix == ".adoc":
                actual_path = self._convert_adoc_to_html(file_path)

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

    def _convert_adoc_to_html(self, adoc_path: str) -> str:
        """Pre-convert AsciiDoc to HTML for Docling processing."""
        try:
            with tempfile.NamedTemporaryFile(
                suffix=".html", delete=False
            ) as tmp:
                tmp_path = tmp.name

            subprocess.run(
                ["asciidoctor", "-b", "html5", "-o", tmp_path, adoc_path],
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            )
            return tmp_path

        except (subprocess.CalledProcessError, FileNotFoundError):
            logger.warning(
                "asciidoctor not available, feeding .adoc directly to Docling: %s",
                adoc_path,
            )
            return adoc_path
