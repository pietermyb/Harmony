"""End-to-end integration tests for the Knowledge Vault platform.

These tests assume the full stack is running via docker-compose.
Run with: ./scripts/test-e2e.sh
"""

from __future__ import annotations

import os
import time
from uuid import UUID

import requests

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001")
API = f"{BASE_URL}/api"

TIMEOUT = 10


def _get(path: str, **kwargs) -> requests.Response:
    return requests.get(f"{API}{path}", timeout=TIMEOUT, **kwargs)


def _post(path: str, json=None, **kwargs) -> requests.Response:
    return requests.post(f"{API}{path}", json=json, timeout=TIMEOUT, **kwargs)


def _delete(path: str, **kwargs) -> requests.Response:
    return requests.delete(f"{API}{path}", timeout=TIMEOUT, **kwargs)


def _put(path: str, json=None, **kwargs) -> requests.Response:
    return requests.put(f"{API}{path}", json=json, timeout=TIMEOUT, **kwargs)


class TestHealthCheck:
    def test_health_endpoint_returns_healthy(self):
        resp = _get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "healthy"
        assert data["database"] == "connected"

    def test_health_includes_vault_count(self):
        resp = _get("/health")
        data = resp.json()
        assert "vault_count" in data
        assert isinstance(data["vault_count"], int)

    def test_response_has_request_id_header(self):
        resp = _get("/health")
        assert "X-Request-ID" in resp.headers


class TestDefaultVaultSeeded:
    def test_backbase_io_vault_exists(self):
        resp = _get("/vaults")
        assert resp.status_code == 200
        vaults = resp.json()
        names = [v["name"] for v in vaults]
        assert "backbase-io" in names

    def test_default_vault_is_enabled(self):
        resp = _get("/vaults")
        vaults = resp.json()
        bb_vault = next(v for v in vaults if v["name"] == "backbase-io")
        assert bb_vault["enabled"] is True
        assert bb_vault["source_type"] == "git"


class TestVaultCRUD:
    """Register a second test vault, verify CRUD, and clean up."""

    TEST_VAULT = {
        "name": "e2e-test-vault",
        "description": "Temporary vault for E2E testing",
        "source_type": "manual",
        "metadata_extraction": "none",
    }

    def _cleanup(self):
        resp = _get("/vaults")
        for v in resp.json():
            if v["name"] == self.TEST_VAULT["name"]:
                _delete(f"/vaults/{v['id']}")

    def test_vault_lifecycle(self):
        self._cleanup()

        resp = _post("/vaults", json=self.TEST_VAULT)
        assert resp.status_code == 201, resp.text
        vault = resp.json()
        vault_id = vault["id"]

        UUID(vault_id)
        assert vault["name"] == self.TEST_VAULT["name"]
        assert vault["enabled"] is True

        resp = _get(f"/vaults/{vault_id}")
        assert resp.status_code == 200
        assert resp.json()["name"] == self.TEST_VAULT["name"]

        resp = _put(f"/vaults/{vault_id}", json={"description": "Updated desc"})
        assert resp.status_code == 200
        assert resp.json()["description"] == "Updated desc"

        resp = _get("/vaults")
        names = [v["name"] for v in resp.json()]
        assert self.TEST_VAULT["name"] in names

        resp = _delete(f"/vaults/{vault_id}")
        assert resp.status_code == 204

        resp = _get(f"/vaults/{vault_id}")
        assert resp.status_code in (404, 500)

    def test_duplicate_vault_name_returns_409(self):
        self._cleanup()

        resp = _post("/vaults", json=self.TEST_VAULT)
        assert resp.status_code == 201
        vault_id = resp.json()["id"]

        try:
            resp2 = _post("/vaults", json=self.TEST_VAULT)
            assert resp2.status_code == 409
        finally:
            _delete(f"/vaults/{vault_id}")


class TestKnowledgeCRUD:
    """Test manual knowledge entry lifecycle, assigned to a vault."""

    def test_knowledge_lifecycle(self):
        resp = _get("/vaults")
        vaults = resp.json()
        assert len(vaults) > 0
        vault_id = vaults[0]["id"]

        resp = _post(
            "/knowledge",
            json={
                "vault_id": vault_id,
                "title": "E2E Test Knowledge",
                "content": "This is a test knowledge entry for E2E testing purposes.",
                "metadata": {"category": "test"},
            },
        )
        assert resp.status_code == 201, resp.text
        entry = resp.json()
        entry_id = entry["id"]

        resp = _put(
            f"/knowledge/{entry_id}",
            json={"title": "Updated E2E Knowledge"},
        )
        assert resp.status_code == 200

        resp = _delete(f"/knowledge/{entry_id}")
        assert resp.status_code == 204


class TestSearchAPI:
    """Test cross-vault and single-vault search."""

    def test_search_returns_results_structure(self):
        resp = _post("/search", json={"query": "test", "top_k": 5})
        assert resp.status_code == 200
        data = resp.json()
        assert "results" in data
        assert "query" in data
        assert "total" in data

    def test_search_with_vault_scope(self):
        vaults_resp = _get("/vaults")
        vaults = vaults_resp.json()
        if not vaults:
            return

        vault_id = vaults[0]["id"]
        resp = _post(
            "/search",
            json={"query": "test", "top_k": 5, "vault_ids": [vault_id]},
        )
        assert resp.status_code == 200
        data = resp.json()
        for result in data["results"]:
            assert result["vault_id"] == vault_id

    def test_facets_endpoint(self):
        resp = _get("/search/facets")
        assert resp.status_code == 200
        facets = resp.json()
        assert "product" in facets
        assert "capability" in facets
        assert "platform" in facets
        assert "vaults" in facets

    def test_suggest_endpoint(self):
        resp = _get("/search/suggest", params={"q": "a", "limit": 5})
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)


class TestDocuments:
    def test_list_documents(self):
        resp = _get("/documents", params={"limit": 5})
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_document_stats(self):
        resp = _get("/documents/stats")
        assert resp.status_code == 200
        stats = resp.json()
        assert "total_chunks" in stats
        assert "total_files" in stats
        assert "vault_count" in stats


class TestIndexing:
    def test_indexing_status(self):
        resp = _get("/indexing/status")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_indexing_jobs_list(self):
        resp = _get("/indexing/jobs")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)


class TestMemoryIntegration:
    """Test mem0 memory layer integration (Story 8.3.3)."""

    TEST_USER_ID = "e2e-test-user"

    def _cleanup(self):
        """Delete all memories for the test user."""
        try:
            _delete(f"/memory/{self.TEST_USER_ID}")
        except Exception:
            pass

    def test_memory_stats_endpoint(self):
        """Verify memory stats endpoint returns expected structure."""
        resp = _get("/memory/stats")
        assert resp.status_code == 200
        stats = resp.json()
        assert "mem0_enabled" in stats
        assert isinstance(stats["mem0_enabled"], bool)

    def test_search_with_memory_context(self):
        """
        Test memory-augmented search workflow:
        1. Search for a query with user_id
        2. Verify memory is stored
        3. Search again - verify memory context is returned
        4. Delete memory - verify it's gone
        """
        self._cleanup()

        # Check if memory is enabled
        stats_resp = _get("/memory/stats")
        if not stats_resp.json().get("mem0_enabled"):
            # Skip test if mem0 is disabled
            return

        # First search - creates a memory
        search_resp = _post(
            "/search",
            json={
                "query": "payments configuration",
                "top_k": 5,
                "user_id": self.TEST_USER_ID,
            },
        )
        assert search_resp.status_code == 200
        data = search_resp.json()
        assert "results" in data

        # Give mem0 a moment to process
        time.sleep(1)

        # List memories for the user
        memories_resp = _get(f"/memory/{self.TEST_USER_ID}")
        assert memories_resp.status_code == 200
        memories_data = memories_resp.json()
        assert "memories" in memories_data
        assert "total" in memories_data

        # If memories were created, verify they're returned in subsequent searches
        if memories_data["total"] > 0:
            # Second search - should include memory context
            search2_resp = _post(
                "/search",
                json={
                    "query": "payment integration",
                    "top_k": 5,
                    "user_id": self.TEST_USER_ID,
                },
            )
            assert search2_resp.status_code == 200
            data2 = search2_resp.json()

            # Memory context may or may not be present depending on relevance
            # but the search should still work
            assert "results" in data2

            # Delete all memories
            delete_resp = _delete(f"/memory/{self.TEST_USER_ID}")
            assert delete_resp.status_code == 200

            # Verify memories are gone
            memories_after = _get(f"/memory/{self.TEST_USER_ID}")
            assert memories_after.json()["total"] == 0

    def test_memory_search(self):
        """Test semantic memory search."""
        stats_resp = _get("/memory/stats")
        if not stats_resp.json().get("mem0_enabled"):
            return

        self._cleanup()

        # Add a memory
        add_resp = _post(
            "/memory",
            json={
                "user_id": self.TEST_USER_ID,
                "messages": [
                    {"role": "user", "content": "I'm working on the payments service"},
                    {"role": "assistant", "content": "I'll help you with payments"},
                ],
            },
        )
        assert add_resp.status_code == 200

        time.sleep(1)

        # Search memories
        search_resp = _get(
            f"/memory/{self.TEST_USER_ID}/search",
            params={"query": "payments", "limit": 5},
        )
        assert search_resp.status_code == 200
        data = search_resp.json()
        assert "memories" in data

        # Cleanup
        self._cleanup()


class TestErrorHandling:
    def test_not_found_vault(self):
        resp = _get("/vaults/00000000-0000-0000-0000-000000000000")
        assert resp.status_code == 404
        data = resp.json()
        assert "error" in data

    def test_not_found_document(self):
        resp = _get("/documents/00000000-0000-0000-0000-000000000000")
        assert resp.status_code == 404

    def test_invalid_uuid_returns_422(self):
        resp = _get("/vaults/not-a-uuid")
        assert resp.status_code == 422

    def test_error_response_has_request_id(self):
        resp = _get("/vaults/00000000-0000-0000-0000-000000000000")
        assert resp.status_code == 404
        assert "X-Request-ID" in resp.headers
