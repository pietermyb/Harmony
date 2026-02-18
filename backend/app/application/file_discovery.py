"""Vault-aware file filtering and metadata extraction."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from app.domain.entities import MetadataExtraction, Vault

VERSION_PATTERN = re.compile(r"^\d{4}\.\d{2}$|^\d+\.\d+\.\d+$|^\d+\.\d+$")


class FileDiscovery:
    def resolve_latest_versions(self, repo_dir: str) -> dict[str, str]:
        """Scan product dirs, detect version subdirs.

        Returns {product: latest_version_path}.
        """
        latest: dict[str, str] = {}
        repo = Path(repo_dir)

        for product_dir in sorted(repo.iterdir()):
            if not product_dir.is_dir() or product_dir.name.startswith("."):
                continue
            versions: list[tuple[str, Path]] = []
            for sub in product_dir.iterdir():
                if sub.is_dir() and VERSION_PATTERN.match(sub.name):
                    versions.append((sub.name, sub))
            if versions:
                versions.sort(key=lambda v: v[0], reverse=True)
                latest[product_dir.name] = str(versions[0][1])

        return latest

    def filter_indexable_files(
        self,
        files: list[str],
        vault: Vault,
        latest_versions: dict[str, str] | None = None,
    ) -> list[str]:
        """Apply vault's exclusion rules and version filtering."""
        result = []
        for f in files:
            if self._is_excluded(f, vault.exclude_patterns):
                continue
            if vault.version_aware and latest_versions:
                if not self._is_latest_version(f, latest_versions):
                    continue
            result.append(f)
        return result

    def extract_metadata(
        self,
        file_path: str,
        strategy: MetadataExtraction,
        repo_dir: str = "",
        docs_base_url: str | None = None,
    ) -> dict[str, Any]:
        """Parse structured metadata per vault's extraction strategy."""
        if strategy == MetadataExtraction.PATH_BASED:
            return self._extract_path_based(file_path, repo_dir, docs_base_url)
        elif strategy == MetadataExtraction.FRONTMATTER:
            return self._extract_frontmatter(file_path)
        return {"file_path": file_path}

    def _extract_path_based(
        self,
        file_path: str,
        repo_dir: str,
        docs_base_url: str | None = None,
    ) -> dict[str, Any]:
        """Extract from path: {product}/{version}/{capability}/{platform}/{filename}."""
        rel = file_path
        if repo_dir:
            try:
                rel = str(Path(file_path).relative_to(repo_dir))
            except ValueError:
                pass

        parts = Path(rel).parts
        meta: dict[str, Any] = {"file_path": file_path}

        if len(parts) >= 1:
            meta["product"] = parts[0]
        if len(parts) >= 2 and VERSION_PATTERN.match(parts[1]):
            meta["version"] = parts[1]
            if len(parts) >= 3:
                meta["capability"] = parts[2]
            if len(parts) >= 4:
                meta["platform"] = parts[3]
        elif len(parts) >= 2:
            meta["capability"] = parts[1]
            if len(parts) >= 3:
                meta["platform"] = parts[2]

        filename = Path(file_path).stem
        for suffix in (
            "understand",
            "reference",
            "configure",
            "manage",
            "install",
            "upgrade",
        ):
            if filename.endswith(f"-{suffix}") or filename == suffix:
                meta["content_type"] = suffix
                break

        if docs_base_url and rel != file_path:
            rel_no_ext = str(Path(rel).with_suffix(""))
            meta["docs_url"] = f"{docs_base_url.rstrip('/')}/{rel_no_ext}"

        return meta

    def _extract_frontmatter(self, file_path: str) -> dict[str, Any]:
        """Parse YAML front matter from Markdown files."""
        meta: dict[str, Any] = {"file_path": file_path}
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
            if content.startswith("---"):
                end = content.find("---", 3)
                if end != -1:
                    import yaml

                    fm = yaml.safe_load(content[3:end])
                    if isinstance(fm, dict):
                        meta.update(fm)
        except Exception:
            pass
        return meta

    def _is_excluded(self, file_path: str, patterns: list[str]) -> bool:
        for pattern in patterns:
            if pattern in file_path:
                return True
        return False

    def _is_latest_version(
        self, file_path: str, latest_versions: dict[str, str]
    ) -> bool:
        for product, latest_path in latest_versions.items():
            if f"/{product}/" in file_path or file_path.startswith(f"{product}/"):
                return latest_path in file_path
        return True
