"""Unit tests for DoclingProcessor — sample .adoc documents, includes, directives.

Docling is a heavy dependency only installed in Docker, so we mock the imports
and test the pure-Python pre-processing methods (include resolution, directive
stripping) plus the orchestration logic.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import MagicMock, patch

import pytest


def _install_docling_stubs():
    """Create stub modules so processor.py can be imported without docling."""
    for mod_name in (
        "docling",
        "docling.document_converter",
        "docling_core",
        "docling_core.transforms",
        "docling_core.transforms.chunker",
        "docling_core.transforms.chunker.hybrid_chunker",
    ):
        if mod_name not in sys.modules:
            stub = ModuleType(mod_name)
            if mod_name == "docling.document_converter":
                stub.DocumentConverter = MagicMock  # type: ignore[attr-defined]
            if mod_name == "docling_core.transforms.chunker.hybrid_chunker":
                stub.HybridChunker = MagicMock  # type: ignore[attr-defined]
            sys.modules[mod_name] = stub


_install_docling_stubs()

from app.adapters.docling.processor import DoclingProcessor  # noqa: E402


@pytest.fixture
def processor():
    return DoclingProcessor(max_tokens=512)


class TestStripAdocDirectives:
    def test_strips_attributes(self):
        content = ":toc: left\n:icons: font\n= Title\n\nParagraph."
        result = DoclingProcessor._strip_adoc_directives(content)
        assert ":toc:" not in result
        assert ":icons:" not in result
        assert "= Title" in result
        assert "Paragraph." in result

    def test_strips_ifdef(self):
        content = (
            "ifdef::backend-html5[]\nSome HTML content\nendif::[]"
            "\n\nKeep this."
        )
        result = DoclingProcessor._strip_adoc_directives(content)
        assert "ifdef::" not in result
        assert "endif::" not in result
        assert "Some HTML content" in result
        assert "Keep this." in result

    def test_strips_ifndef(self):
        content = "ifndef::env-github[]\nContent\nendif::[]"
        result = DoclingProcessor._strip_adoc_directives(content)
        assert "ifndef::" not in result

    def test_preserves_normal_content(self):
        content = "= Title\n\nThis is a paragraph.\n\n* List item"
        result = DoclingProcessor._strip_adoc_directives(content)
        assert result.strip() == content.strip()


class TestResolveIncludes:
    def test_resolves_simple_include(self, processor, tmp_path):
        partial = tmp_path / "partials" / "snippet.adoc"
        partial.parent.mkdir()
        partial.write_text("Included content here.")

        content = "= Doc\n\ninclude::partials/snippet.adoc[]\n\nAfter."
        result = processor._resolve_includes(content, str(tmp_path), depth=0)
        assert "Included content here." in result
        assert "include::" not in result

    def test_replaces_partialsdir_variable(self, processor, tmp_path):
        partial = tmp_path / "partials" / "note.adoc"
        partial.parent.mkdir()
        partial.write_text("Note text.")

        content = "include::{partialsdir}/note.adoc[]"
        result = processor._resolve_includes(content, str(tmp_path), depth=0)
        assert "Note text." in result

    def test_missing_include_removed(self, processor, tmp_path):
        content = "Before\ninclude::missing/file.adoc[]\nAfter"
        result = processor._resolve_includes(content, str(tmp_path), depth=0)
        assert "include::" not in result
        assert "Before" in result
        assert "After" in result

    def test_depth_limit(self, processor, tmp_path):
        f = tmp_path / "a.adoc"
        f.write_text("include::a.adoc[]")

        content = "include::a.adoc[]"
        result = processor._resolve_includes(content, str(tmp_path), depth=4)
        assert "include::a.adoc[]" in result

    def test_nested_includes(self, processor, tmp_path):
        (tmp_path / "inner.adoc").write_text("INNER")
        (tmp_path / "outer.adoc").write_text(
            "OUTER-START\ninclude::inner.adoc[]\nOUTER-END"
        )
        content = "include::outer.adoc[]"
        result = processor._resolve_includes(content, str(tmp_path), depth=0)
        assert "OUTER-START" in result
        assert "INNER" in result
        assert "OUTER-END" in result


class TestProcessFile:
    def test_unsupported_format_returns_empty(self, processor, tmp_path):
        f = tmp_path / "data.csv"
        f.write_text("a,b,c\n1,2,3")
        result = processor.process_file(str(f))
        assert result == []

    def test_process_markdown(self, processor, tmp_path):
        f = tmp_path / "doc.md"
        f.write_text("# Title\n\nParagraph.")

        mock_chunk = MagicMock()
        mock_chunk.text = "Paragraph."
        mock_chunk.heading = "Title"

        mock_result = MagicMock()
        mock_result.document = MagicMock()

        with patch.object(processor, "_converter") as mock_converter:
            mock_converter.convert.return_value = mock_result
            with patch(
                "app.adapters.docling.processor.HybridChunker"
            ) as MockChunker:
                MockChunker.return_value.chunk.return_value = [mock_chunk]
                result = processor.process_file(str(f))

        assert len(result) == 1
        assert result[0].text == "Paragraph."
        assert result[0].heading == "Title"
        assert result[0].index == 0

    def test_process_adoc_calls_prepare(self, processor, tmp_path):
        f = tmp_path / "guide.adoc"
        f.write_text("= Guide\n\nSome content.")

        with patch.object(
            processor, "_prepare_adoc", return_value=str(f)
        ) as mock_prep:
            mock_chunk = MagicMock()
            mock_chunk.text = "Some content."
            mock_chunk.heading = "Guide"

            mock_result = MagicMock()
            mock_result.document = MagicMock()

            with patch.object(processor, "_converter") as mock_converter:
                mock_converter.convert.return_value = mock_result
                with patch(
                    "app.adapters.docling.processor.HybridChunker"
                ) as MockChunker:
                    MockChunker.return_value.chunk.return_value = [mock_chunk]
                    result = processor.process_file(str(f))

            mock_prep.assert_called_once_with(str(f))

    def test_graceful_failure(self, processor, tmp_path):
        f = tmp_path / "broken.html"
        f.write_text("<html><broken>")

        with patch.object(processor, "_converter") as mock_converter:
            mock_converter.convert.side_effect = Exception("parse error")
            result = processor.process_file(str(f))

        assert result == []


class TestConvertAdocToHtml:
    def test_falls_back_when_asciidoctor_missing(self, processor, tmp_path):
        f = tmp_path / "test.adoc"
        f.write_text("= Test")

        with patch("subprocess.run", side_effect=FileNotFoundError):
            result = processor._convert_adoc_to_html(str(f))
        assert result == str(f)

    def test_falls_back_on_process_error(self, processor, tmp_path):
        f = tmp_path / "test.adoc"
        f.write_text("= Test")

        import subprocess as sp

        with patch(
            "subprocess.run",
            side_effect=sp.CalledProcessError(1, "asciidoctor"),
        ):
            result = processor._convert_adoc_to_html(str(f))
        assert result == str(f)
