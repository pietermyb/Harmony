"""Knowledge graph visualization API routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.adapters.persistence.document_repo import DocumentRepositoryPG

from .dependencies import get_document_repo

router = APIRouter(prefix="/graph")


@router.get("/relationships")
async def get_relationships(
    vault_id: UUID | None = Query(None),
    relationship_type: str = Query("all", description="all, product, capability, platform, semantic"),
    limit: int = Query(500, ge=1, le=2000),
    doc_repo: DocumentRepositoryPG = Depends(get_document_repo),
):
    """
    Generate a graph of document relationships.
    
    Returns nodes and edges for visualization:
    - Nodes: Products, capabilities, platforms, or documents
    - Edges: Relationships between them
    """
    
    try:
        # Get documents with metadata
        docs = await doc_repo.list_documents(
            vault_id=vault_id,
            offset=0,
            limit=limit
        )
        
        nodes = []
        edges = []
        node_ids = set()
        
        # Build product-capability-platform hierarchy
        if relationship_type in ["all", "product", "capability", "platform"]:
            products = {}
            capabilities = {}
            platforms = {}
            
            for doc in docs:
                # Track products
                if doc.product:
                    if doc.product not in products:
                        products[doc.product] = {
                            "id": f"product:{doc.product}",
                            "label": doc.product,
                            "type": "product",
                            "count": 0
                        }
                    products[doc.product]["count"] += 1
                    
                    # Track capabilities within products
                    if doc.capability:
                        cap_id = f"capability:{doc.product}:{doc.capability}"
                        if cap_id not in capabilities:
                            capabilities[cap_id] = {
                                "id": cap_id,
                                "label": doc.capability,
                                "type": "capability",
                                "product": doc.product,
                                "count": 0
                            }
                        capabilities[cap_id]["count"] += 1
                        
                        # Create edge from product to capability
                        edge_id = f"{products[doc.product]['id']}->{cap_id}"
                        if edge_id not in node_ids:
                            edges.append({
                                "from": products[doc.product]["id"],
                                "to": cap_id,
                                "type": "has_capability"
                            })
                            node_ids.add(edge_id)
                    
                    # Track platforms
                    if doc.platform:
                        plat_id = f"platform:{doc.platform}"
                        if plat_id not in platforms:
                            platforms[plat_id] = {
                                "id": plat_id,
                                "label": doc.platform,
                                "type": "platform",
                                "count": 0
                            }
                        platforms[plat_id]["count"] += 1
                        
                        # Create edge from product to platform
                        edge_id = f"{products[doc.product]['id']}->{plat_id}"
                        if edge_id not in node_ids:
                            edges.append({
                                "from": products[doc.product]["id"],
                                "to": plat_id,
                                "type": "supports_platform"
                            })
                            node_ids.add(edge_id)
            
            # Add all nodes
            nodes.extend(products.values())
            nodes.extend(capabilities.values())
            nodes.extend(platforms.values())
        
        # Build file hierarchy relationships
        if relationship_type == "files":
            file_hierarchy = {}
            
            for doc in docs[:100]:  # Limit for file view
                parts = doc.file_path.split("/")
                
                # Create hierarchy nodes
                for i in range(len(parts)):
                    path = "/".join(parts[:i+1])
                    if path not in file_hierarchy:
                        file_hierarchy[path] = {
                            "id": f"file:{path}",
                            "label": parts[i],
                            "type": "file" if i == len(parts) - 1 else "folder",
                            "full_path": path
                        }
                        
                        # Create edge to parent
                        if i > 0:
                            parent_path = "/".join(parts[:i])
                            edges.append({
                                "from": f"file:{parent_path}",
                                "to": f"file:{path}",
                                "type": "contains"
                            })
            
            nodes.extend(file_hierarchy.values())
        
        return {
            "nodes": nodes,
            "edges": edges,
            "total_documents": len(docs),
            "relationship_type": relationship_type
        }
    except Exception as e:
        # Temporary debug logging
        import traceback
        import sys
        error_details = {
            "error_type": type(e).__name__,
            "error_message": str(e),
            "traceback": traceback.format_exc()
        }
        print(f"ERROR in get_relationships: {error_details}", file=sys.stderr)
        raise


@router.get("/stats")
async def get_graph_stats(
    vault_id: UUID | None = Query(None),
    doc_repo: DocumentRepositoryPG = Depends(get_document_repo),
):
    """Get statistics about the knowledge graph."""
    
    docs = await doc_repo.list_documents(
        vault_id=vault_id,
        offset=0,
        limit=10000
    )
    
    products = set()
    capabilities = set()
    platforms = set()
    content_types = set()
    
    for doc in docs:
        if doc.product:
            products.add(doc.product)
        if doc.capability:
            capabilities.add(doc.capability)
        if doc.platform:
            platforms.add(doc.platform)
        if doc.content_type:
            content_types.add(doc.content_type)
    
    return {
        "total_documents": len(docs),
        "unique_products": len(products),
        "unique_capabilities": len(capabilities),
        "unique_platforms": len(platforms),
        "unique_content_types": len(content_types),
        "products": sorted(list(products)),
        "capabilities": sorted(list(capabilities)),
        "platforms": sorted(list(platforms)),
        "content_types": sorted(list(content_types))
    }
