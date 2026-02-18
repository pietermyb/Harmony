"""Unit tests for FileDiscovery — version resolution, exclusion, metadata extraction."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.application.file_discovery import FileDiscovery
from app.domain.entities import MetadataExtraction, SourceType, Vault


@pytest.fixture
def discovery():
    return FileDiscovery()


@pytest.fixture
def vault_git():
    return Vault(
        name="test-vault",
        source_type=SourceType.GIT,
        file_extensions=[".adoc"],
        exclude_patterns=["_config.adoc", "images/", "archive/"],
        version_aware=True,
        metadata_extraction=MetadataExtraction.PATH_BASED,
    )


@pytest.fixture
def vault_md():
    return Vault(
        name="wiki-vault",
        source_type=SourceType.GIT,
        file_extensions=[".md"],
        exclude_patterns=[],
        version_aware=False,
        metadata_extraction=MetadataExtraction.FRONTMATTER,
    )


class TestResolveLatestVersions:
    def test_finds_latest_calver(self, discovery, tmp_path):
        product = tmp_path / "retail-banking"
        (product / "2024.06").mkdir(parents=True)
        (product / "2024.10").mkdir()
        (product / "2025.02").mkdir()

        result = discovery.resolve_latest_versions(str(tmp_path))
        assert "retail-banking" in result
        assert "2025.02" in result["retail-banking"]

    def test_finds_latest_semver(self, discovery, tmp_path):
        product = tmp_path / "some-lib"
        (product / "1.0.0").mkdir(parents=True)
        (product / "2.1.0").mkdir()
        (product / "2.0.3").mkdir()

        result = discovery.resolve_latest_versions(str(tmp_path))
        assert "2.1.0" in result["some-lib"]

    def test_ignores_non_version_dirs(self, discovery, tmp_path):
        product = tmp_path / "retail"
        (product / "docs").mkdir(parents=True)
        (product / "images").mkdir()

        result = discovery.resolve_latest_versions(str(tmp_path))
        assert "retail" not in result

    def test_skips_hidden_dirs(self, discovery, tmp_path):
        (tmp_path / ".git").mkdir()
        (tmp_path / "product" / "2024.01").mkdir(parents=True)

        result = discovery.resolve_latest_versions(str(tmp_path))
        assert ".git" not in result

    def test_empty_dir(self, discovery, tmp_path):
        result = discovery.resolve_latest_versions(str(tmp_path))
        assert result == {}

    def test_multiple_products(self, discovery, tmp_path):
        (tmp_path / "product-a" / "2024.06").mkdir(parents=True)
        (tmp_path / "product-a" / "2025.01").mkdir()
        (tmp_path / "product-b" / "1.0").mkdir(parents=True)
        (tmp_path / "product-b" / "2.0").mkdir()

        result = discovery.resolve_latest_versions(str(tmp_path))
        assert len(result) == 2
        assert "2025.01" in result["product-a"]
        assert "2.0" in result["product-b"]


class TestFilterIndexableFiles:
    def test_excludes_patterns(self, discovery, vault_git):
        files = [
            "/repo/product/2025.01/guide.adoc",
            "/repo/product/2025.01/_config.adoc",
            "/repo/product/2025.01/images/logo.adoc",
            "/repo/product/2025.01/archive/old.adoc",
        ]
        latest = {"product": "/repo/product/2025.01"}
        result = discovery.filter_indexable_files(files, vault_git, latest)
        assert len(result) == 1
        assert result[0].endswith("guide.adoc")

    def test_version_filtering(self, discovery, vault_git):
        files = [
            "/repo/product/2025.01/guide.adoc",
            "/repo/product/2024.06/guide.adoc",
        ]
        latest = {"product": "/repo/product/2025.01"}
        result = discovery.filter_indexable_files(files, vault_git, latest)
        assert len(result) == 1
        assert "2025.01" in result[0]

    def test_no_version_filtering_when_not_version_aware(self, discovery, vault_md):
        files = ["/repo/old/doc.md", "/repo/new/doc.md"]
        result = discovery.filter_indexable_files(files, vault_md)
        assert len(result) == 2

    def test_empty_files_list(self, discovery, vault_git):
        result = discovery.filter_indexable_files([], vault_git)
        assert result == []

    def test_no_exclude_patterns(self, discovery):
        vault = Vault(name="open", exclude_patterns=[])
        files = ["/a.adoc", "/b.adoc"]
        result = discovery.filter_indexable_files(files, vault)
        assert len(result) == 2


class TestExtractMetadata:
    def test_path_based_full(self, discovery):
        meta = discovery.extract_metadata(
            "/repo/retail-banking/2025.01/payments/web/payments-configure.adoc",
            MetadataExtraction.PATH_BASED,
            "/repo",
        )
        assert meta["product"] == "retail-banking"
        assert meta["version"] == "2025.01"
        assert meta["capability"] == "payments"
        assert meta["platform"] == "web"
        assert meta["content_type"] == "configure"

    def test_path_based_no_version(self, discovery):
        meta = discovery.extract_metadata(
            "/repo/toolkit/auth/api-reference.adoc",
            MetadataExtraction.PATH_BASED,
            "/repo",
        )
        assert meta["product"] == "toolkit"
        assert "version" not in meta
        assert meta["capability"] == "auth"
        assert meta["content_type"] == "reference"

    def test_path_based_content_type_detection(self, discovery):
        for suffix in ("understand", "reference", "configure", "manage", "install", "upgrade"):
            meta = discovery.extract_metadata(
                f"/repo/product/2025.01/cap/web/{suffix}.adoc",
                MetadataExtraction.PATH_BASED,
                "/repo",
            )
            assert meta["content_type"] == suffix

    def test_none_strategy(self, discovery):
        meta = discovery.extract_metadata(
            "/repo/some/file.adoc",
            MetadataExtraction.NONE,
        )
        assert meta == {"file_path": "/repo/some/file.adoc"}

    def test_frontmatter_strategy(self, discovery, tmp_path):
        md_file = tmp_path / "doc.md"
        md_file.write_text("---\ntitle: Hello\ntags: [a, b]\n---\n# Content")

        meta = discovery.extract_metadata(
            str(md_file),
            MetadataExtraction.FRONTMATTER,
        )
        assert meta["title"] == "Hello"
        assert meta["tags"] == ["a", "b"]

    def test_frontmatter_no_frontmatter(self, discovery, tmp_path):
        md_file = tmp_path / "plain.md"
        md_file.write_text("# Just content, no front matter")

        meta = discovery.extract_metadata(
            str(md_file),
            MetadataExtraction.FRONTMATTER,
        )
        assert "title" not in meta
        assert "file_path" in meta

    def test_frontmatter_invalid_yaml(self, discovery, tmp_path):
        md_file = tmp_path / "bad.md"
        md_file.write_text("---\n: invalid: yaml: [}\n---\nContent")

        meta = discovery.extract_metadata(
            str(md_file),
            MetadataExtraction.FRONTMATTER,
        )
        assert "file_path" in meta
