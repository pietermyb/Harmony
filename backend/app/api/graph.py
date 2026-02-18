"""Knowledge graph visualization API routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.adapters.persistence.document_repo import DocumentRepositoryPG
from app.adapters.persistence.vault_repo import VaultRepositoryPG

from .dependencies import get_document_repo, get_vault_repo

router = APIRouter(prefix="/graph")

_RELATIONSHIP_TYPES = {"all", "product", "capability", "platform", "files", "vault_view"}


@router.get("/relationships")
async def get_relationships(
    vault_id: UUID | None = Query(None),
    relationship_type: str = Query(
        "all",
        description="all, product, capability, platform, files, vault_view",
    ),
    limit: int = Query(500, ge=1, le=2000),
    doc_repo: DocumentRepositoryPG = Depends(get_document_repo),
    vault_repo: VaultRepositoryPG = Depends(get_vault_repo),
):
    """
    Generate a graph of document relationships.

    Supports multiple relationship_type values:
    - all: Product → Capability → Platform hierarchy (with vault fallback)
    - product/capability/platform: filter to that dimension only
    - files: file-system hierarchy
    - vault_view: Vault → Content-Type → Document (works for any vault)
    """
    try:
        if relationship_type not in _RELATIONSHIP_TYPES:
            relationship_type = "all"

        # Fetch file-level aggregated documents (avoids duplicate processing of chunks)
        files = await doc_repo.list_distinct_files(vault_id=vault_id, limit=limit)

        nodes: list[dict] = []
        edges: list[dict] = []
        node_ids: set[str] = set()

        def _add_node(node: dict) -> None:
            if node["id"] not in node_ids:
                nodes.append(node)
                node_ids.add(node["id"])

        def _add_edge(from_id: str, to_id: str, edge_type: str) -> None:
            edge_id = f"{from_id}->{to_id}"
            if edge_id not in node_ids:
                edges.append({"from": from_id, "to": to_id, "type": edge_type})
                node_ids.add(edge_id)

        # Fetch vault names for labelling
        all_vaults = await vault_repo.list_all()
        vault_name_map = {str(v.id): v.name for v in all_vaults}

        if relationship_type == "vault_view":
            _build_vault_view(files, vault_name_map, _add_node, _add_edge)

        elif relationship_type == "files":
            _build_file_hierarchy(files[:100], _add_node, _add_edge)

        else:
            # product / capability / platform / all — with vault fallback for unclassified docs
            _build_classification_hierarchy(
                files, vault_name_map, relationship_type, _add_node, _add_edge
            )

        return {
            "nodes": nodes,
            "edges": edges,
            "total_documents": len(files),
            "relationship_type": relationship_type,
        }

    except Exception:
        import sys
        import traceback

        print(
            f"ERROR in get_relationships: {traceback.format_exc()}",
            file=sys.stderr,
        )
        raise


def _build_vault_view(
    files: list[dict],
    vault_name_map: dict[str, str],
    add_node,
    add_edge,
) -> None:
    """Vault → Content-Type → Document hierarchy."""
    for f in files:
        vault_node_id = f"vault:{f['vault_id']}"
        vault_label = vault_name_map.get(f["vault_id"], f["vault_id"][:8])
        add_node({"id": vault_node_id, "label": vault_label, "type": "vault"})

        content_type = f["content_type"] or "uncategorised"
        ct_node_id = f"ct:{f['vault_id']}:{content_type}"
        add_node({"id": ct_node_id, "label": content_type, "type": "content_type"})
        add_edge(vault_node_id, ct_node_id, "has_content_type")

        doc_node_id = f"doc:{f['vault_id']}:{f['file_path']}"
        doc_label = f["title"] or f["file_path"].split("/")[-1]
        add_node(
            {
                "id": doc_node_id,
                "label": doc_label,
                "type": "document",
                "full_path": f["file_path"],
                "count": f["chunk_count"],
            }
        )
        add_edge(ct_node_id, doc_node_id, "contains")


def _build_classification_hierarchy(
    files: list[dict],
    vault_name_map: dict[str, str],
    relationship_type: str,
    add_node,
    add_edge,
) -> None:
    """Product → Capability → Platform hierarchy, with vault fallback."""
    for f in files:
        has_product = bool(f.get("product"))
        has_capability = bool(f.get("capability"))
        has_platform = bool(f.get("platform"))

        if not has_product:
            # Fallback: group unclassified docs under their vault node
            vault_node_id = f"vault:{f['vault_id']}"
            vault_label = vault_name_map.get(f["vault_id"], f["vault_id"][:8])
            add_node({"id": vault_node_id, "label": vault_label, "type": "vault"})

            content_type = f["content_type"] or "uncategorised"
            ct_node_id = f"ct:{f['vault_id']}:{content_type}"
            add_node({"id": ct_node_id, "label": content_type, "type": "content_type"})
            add_edge(vault_node_id, ct_node_id, "has_content_type")
            continue

        # Filter by requested dimension
        if relationship_type == "capability" and not has_capability:
            continue
        if relationship_type == "platform" and not has_platform:
            continue

        product_id = f"product:{f['product']}"
        add_node(
            {"id": product_id, "label": f["product"], "type": "product", "count": 0}
        )

        if has_capability and relationship_type in ("all", "capability"):
            cap_id = f"capability:{f['product']}:{f['capability']}"
            add_node(
                {
                    "id": cap_id,
                    "label": f["capability"],
                    "type": "capability",
                    "product": f["product"],
                    "count": 0,
                }
            )
            add_edge(product_id, cap_id, "has_capability")

        if has_platform and relationship_type in ("all", "platform"):
            plat_id = f"platform:{f['platform']}"
            add_node(
                {"id": plat_id, "label": f["platform"], "type": "platform", "count": 0}
            )
            add_edge(product_id, plat_id, "supports_platform")


def _build_file_hierarchy(files: list[dict], add_node, add_edge) -> None:
    """Filesystem folder/file hierarchy."""
    hierarchy: dict[str, bool] = {}

    for f in files:
        parts = f["file_path"].split("/")
        for i in range(len(parts)):
            path = "/".join(parts[: i + 1])
            if path not in hierarchy:
                hierarchy[path] = i == len(parts) - 1
                if i > 0:
                    parent = "/".join(parts[:i])
                    add_edge(f"file:{parent}", f"file:{path}", "contains")

            add_node(
                {
                    "id": f"file:{path}",
                    "label": parts[i],
                    "type": "file" if i == len(parts) - 1 else "folder",
                    "full_path": path,
                }
            )


@router.get("/stats")
async def get_graph_stats(
    vault_id: UUID | None = Query(None),
    doc_repo: DocumentRepositoryPG = Depends(get_document_repo),
    vault_repo: VaultRepositoryPG = Depends(get_vault_repo),
):
    """Get statistics about the knowledge graph."""
    docs = await doc_repo.list_documents(vault_id=vault_id, offset=0, limit=10000)

    products: set[str] = set()
    capabilities: set[str] = set()
    platforms: set[str] = set()
    content_types: set[str] = set()

    for doc in docs:
        if doc.product:
            products.add(doc.product)
        if doc.capability:
            capabilities.add(doc.capability)
        if doc.platform:
            platforms.add(doc.platform)
        if doc.content_type:
            content_types.add(doc.content_type)

    all_vaults = await vault_repo.list_all()
    vault_names = [v.name for v in all_vaults]

    return {
        "total_documents": len(docs),
        "unique_products": len(products),
        "unique_capabilities": len(capabilities),
        "unique_platforms": len(platforms),
        "unique_content_types": len(content_types),
        "products": sorted(products),
        "capabilities": sorted(capabilities),
        "platforms": sorted(platforms),
        "content_types": sorted(content_types),
        "vault_names": vault_names,
    }
