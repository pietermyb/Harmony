"""Knowledge graph visualization API routes — tag-driven views."""

from __future__ import annotations

import math
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.adapters.persistence.document_repo import DocumentRepositoryPG
from app.adapters.persistence.models import DocumentModel
from app.adapters.persistence.tag_repo import TagRepository
from app.adapters.persistence.vault_repo import VaultRepositoryPG

from .dependencies import get_document_repo, get_tag_repo, get_vault_repo

router = APIRouter(prefix="/graph")

_RELATIONSHIP_TYPES = {
    "topic_map",
    "technology_map",
    "concept_network",
    "vault_view",
    "files",
}


@router.get("/relationships")
async def get_relationships(
    vault_id: UUID | None = Query(None),
    relationship_type: str = Query(
        "topic_map",
        description="topic_map, technology_map, concept_network, vault_view, files",
    ),
    limit: int = Query(500, ge=1, le=2000),
    doc_repo: DocumentRepositoryPG = Depends(get_document_repo),
    vault_repo: VaultRepositoryPG = Depends(get_vault_repo),
    tag_repo: TagRepository = Depends(get_tag_repo),
):
    """Generate a tag-driven knowledge graph."""
    try:
        if relationship_type not in _RELATIONSHIP_TYPES:
            relationship_type = "topic_map"

        nodes: list[dict] = []
        edges: list[dict] = []
        node_ids: set[str] = set()

        def _add_node(node: dict) -> None:
            if node["id"] not in node_ids:
                nodes.append(node)
                node_ids.add(node["id"])

        def _add_edge(from_id: str, to_id: str, edge_type: str, **extra) -> None:
            edge_id = f"{from_id}->{to_id}"
            if edge_id not in node_ids:
                edge = {"from": from_id, "to": to_id, "type": edge_type, **extra}
                edges.append(edge)
                node_ids.add(edge_id)

        all_vaults = await vault_repo.list_all()
        vault_name_map = {str(v.id): v.name for v in all_vaults}

        if relationship_type == "topic_map":
            await _build_topic_map(tag_repo, doc_repo, vault_id, _add_node, _add_edge)
        elif relationship_type == "technology_map":
            await _build_technology_map(tag_repo, doc_repo, vault_id, _add_node, _add_edge)
        elif relationship_type == "concept_network":
            await _build_concept_network(tag_repo, vault_id, _add_node, _add_edge)
        elif relationship_type == "vault_view":
            await _build_vault_view(tag_repo, doc_repo, vault_id, vault_name_map, _add_node, _add_edge)
        elif relationship_type == "files":
            files = await doc_repo.list_distinct_files(vault_id=vault_id, limit=100)
            _build_file_hierarchy(files, _add_node, _add_edge)

        files_for_count = await doc_repo.list_distinct_files(vault_id=vault_id, limit=limit)

        return {
            "nodes": nodes,
            "edges": edges,
            "total_documents": len(files_for_count),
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


# ---------------------------------------------------------------------------
# Tag-based graph builders
# ---------------------------------------------------------------------------


async def _fetch_doc_info(
    doc_repo: DocumentRepositoryPG, doc_ids: list[UUID]
) -> dict[UUID, dict]:
    """Batch-fetch document title/path for a list of IDs."""
    if not doc_ids:
        return {}
    stmt = select(
        DocumentModel.id, DocumentModel.title, DocumentModel.file_path
    ).where(DocumentModel.id.in_(doc_ids))
    result = await doc_repo._session.execute(stmt)
    return {
        r.id: {"title": r.title, "file_path": r.file_path}
        for r in result.all()
    }


async def _build_topic_map(
    tag_repo: TagRepository,
    doc_repo: DocumentRepositoryPG,
    vault_id: UUID | None,
    add_node,
    add_edge,
) -> None:
    """Topic tags as hubs, documents as leaves."""
    top_topics = await tag_repo.get_top_tags(vault_id=vault_id, tag_type="topic", limit=30)

    for t in top_topics:
        node_id = f"topic:{t['tag_value']}"
        size = max(10, int(10 + math.log1p(t["count"]) * 5))
        add_node({
            "id": node_id,
            "label": t["tag_value"],
            "type": "topic",
            "count": t["count"],
            "size": size,
        })

        doc_ids = await tag_repo.get_documents_by_tag("topic", t["tag_value"], vault_id)
        doc_infos = await _fetch_doc_info(doc_repo, doc_ids[:20])
        for did, info in doc_infos.items():
            doc_node_id = f"doc:{did}"
            add_node({
                "id": doc_node_id,
                "label": info["title"] or info["file_path"].split("/")[-1],
                "type": "document",
                "full_path": info["file_path"],
            })
            add_edge(doc_node_id, node_id, "has_topic")


async def _build_technology_map(
    tag_repo: TagRepository,
    doc_repo: DocumentRepositoryPG,
    vault_id: UUID | None,
    add_node,
    add_edge,
) -> None:
    """Technology tags as hubs, documents as leaves."""
    top_techs = await tag_repo.get_top_tags(vault_id=vault_id, tag_type="technology", limit=30)

    for t in top_techs:
        node_id = f"technology:{t['tag_value']}"
        size = max(10, int(10 + math.log1p(t["count"]) * 5))
        add_node({
            "id": node_id,
            "label": t["tag_value"],
            "type": "technology",
            "count": t["count"],
            "size": size,
        })

        doc_ids = await tag_repo.get_documents_by_tag("technology", t["tag_value"], vault_id)
        doc_infos = await _fetch_doc_info(doc_repo, doc_ids[:20])
        for did, info in doc_infos.items():
            doc_node_id = f"doc:{did}"
            add_node({
                "id": doc_node_id,
                "label": info["title"] or info["file_path"].split("/")[-1],
                "type": "document",
                "full_path": info["file_path"],
            })
            add_edge(doc_node_id, node_id, "uses_technology")


async def _build_concept_network(
    tag_repo: TagRepository,
    vault_id: UUID | None,
    add_node,
    add_edge,
) -> None:
    """Tags as nodes, co-occurrence edges. Organic concept clusters."""
    co_occurrences = await tag_repo.get_tag_co_occurrences(
        vault_id=vault_id, min_count=2, limit=300
    )

    tag_counts: dict[tuple[str, str], int] = {}
    for co in co_occurrences:
        key_a = (co["tag_a_type"], co["tag_a_value"])
        key_b = (co["tag_b_type"], co["tag_b_value"])
        tag_counts[key_a] = tag_counts.get(key_a, 0) + co["shared_count"]
        tag_counts[key_b] = tag_counts.get(key_b, 0) + co["shared_count"]

    # Limit to top 100 tags by total co-occurrence weight
    top_tags = sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)[:100]
    allowed_tags = {k for k, _ in top_tags}

    for (tag_type, tag_value), weight in top_tags:
        node_id = f"{tag_type}:{tag_value}"
        add_node({
            "id": node_id,
            "label": tag_value,
            "type": tag_type,
            "count": weight,
        })

    for co in co_occurrences:
        key_a = (co["tag_a_type"], co["tag_a_value"])
        key_b = (co["tag_b_type"], co["tag_b_value"])
        if key_a in allowed_tags and key_b in allowed_tags:
            from_id = f"{co['tag_a_type']}:{co['tag_a_value']}"
            to_id = f"{co['tag_b_type']}:{co['tag_b_value']}"
            add_edge(from_id, to_id, "co_occurs", width=co["shared_count"])


async def _build_vault_view(
    tag_repo: TagRepository,
    doc_repo: DocumentRepositoryPG,
    vault_id: UUID | None,
    vault_name_map: dict[str, str],
    add_node,
    add_edge,
) -> None:
    """Vault → domain tags → topic tags.  Falls back to content_type if no tags."""
    top_domains = await tag_repo.get_top_tags(vault_id=vault_id, tag_type="domain", limit=20)
    top_topics = await tag_repo.get_top_tags(vault_id=vault_id, tag_type="topic", limit=30)

    if top_domains or top_topics:
        # Show vault nodes connected to domain/topic tags
        files = await doc_repo.list_distinct_files(vault_id=vault_id, limit=500)
        vault_ids_seen: set[str] = set()
        for f in files:
            vid = f["vault_id"]
            if vid not in vault_ids_seen:
                vault_ids_seen.add(vid)
                vault_node_id = f"vault:{vid}"
                vault_label = vault_name_map.get(vid, vid[:8])
                add_node({"id": vault_node_id, "label": vault_label, "type": "vault"})

        for d in top_domains:
            domain_id = f"domain:{d['tag_value']}"
            add_node({
                "id": domain_id,
                "label": d["tag_value"],
                "type": "domain",
                "count": d["count"],
            })
            for vid in vault_ids_seen:
                add_edge(f"vault:{vid}", domain_id, "in_domain")

        for t in top_topics:
            topic_id = f"topic:{t['tag_value']}"
            add_node({
                "id": topic_id,
                "label": t["tag_value"],
                "type": "topic",
                "count": t["count"],
            })
            # Connect topics to their most relevant domain (if any co-occurrence)
            # For simplicity, connect topics to all vault nodes
            for vid in vault_ids_seen:
                add_edge(f"vault:{vid}", topic_id, "has_topic")
    else:
        # Fallback: vault → content_type → document
        files = await doc_repo.list_distinct_files(vault_id=vault_id, limit=200)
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
            add_node({
                "id": doc_node_id,
                "label": doc_label,
                "type": "document",
                "full_path": f["file_path"],
                "count": f["chunk_count"],
            })
            add_edge(ct_node_id, doc_node_id, "contains")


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


# ---------------------------------------------------------------------------
# Stats endpoint
# ---------------------------------------------------------------------------


@router.get("/stats")
async def get_graph_stats(
    vault_id: UUID | None = Query(None),
    doc_repo: DocumentRepositoryPG = Depends(get_document_repo),
    vault_repo: VaultRepositoryPG = Depends(get_vault_repo),
    tag_repo: TagRepository = Depends(get_tag_repo),
):
    """Tag-based graph statistics."""
    docs = await doc_repo.list_documents(vault_id=vault_id, offset=0, limit=10000)

    top_topics = await tag_repo.get_top_tags(vault_id=vault_id, tag_type="topic", limit=50)
    top_techs = await tag_repo.get_top_tags(vault_id=vault_id, tag_type="technology", limit=50)
    top_entities = await tag_repo.get_top_tags(vault_id=vault_id, tag_type="entity", limit=50)
    top_domains = await tag_repo.get_top_tags(vault_id=vault_id, tag_type="domain", limit=50)
    top_content_types = await tag_repo.get_top_tags(vault_id=vault_id, tag_type="content_type", limit=50)

    total_tags = sum(
        len(lst) for lst in [top_topics, top_techs, top_entities, top_domains, top_content_types]
    )

    all_vaults = await vault_repo.list_all()
    vault_names = [v.name for v in all_vaults]

    return {
        "total_documents": len(docs),
        "unique_topics": len(top_topics),
        "unique_technologies": len(top_techs),
        "unique_entities": len(top_entities),
        "unique_domains": len(top_domains),
        "unique_content_types": len(top_content_types),
        "total_tags": total_tags,
        "top_topics": [t["tag_value"] for t in top_topics[:5]],
        "top_technologies": [t["tag_value"] for t in top_techs[:5]],
        "top_entities": [t["tag_value"] for t in top_entities[:5]],
        "top_domains": [t["tag_value"] for t in top_domains[:5]],
        "vault_names": vault_names,
    }
