"""ApiSpecFetcher — fetches and parses OpenAPI specs, then calls individual endpoints."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.domain.entities import ApiAuthType

logger = logging.getLogger(__name__)

_SKIP_PATH_PREFIXES = ("/openapi", "/docs", "/redoc", "/health")


class ApiSpecFetcher:
    def __init__(
        self,
        auth_type: ApiAuthType | None = None,
        username: str | None = None,
        password: str | None = None,
        token: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._auth_type = auth_type or ApiAuthType.NONE
        self._username = username
        self._password = password
        self._token = token
        self._timeout = timeout

    # ------------------------------------------------------------------
    # Auth helpers
    # ------------------------------------------------------------------

    def _auth_headers(self) -> dict[str, str]:
        if self._auth_type == ApiAuthType.BEARER and self._token:
            return {"Authorization": f"Bearer {self._token}"}
        return {}

    def _httpx_auth(self) -> httpx.BasicAuth | None:
        if self._auth_type == ApiAuthType.BASIC and self._username and self._password:
            return httpx.BasicAuth(self._username, self._password)
        return None

    # ------------------------------------------------------------------
    # OpenAPI spec retrieval
    # ------------------------------------------------------------------

    async def fetch_spec(self, spec_url: str) -> dict[str, Any]:
        """Fetch and return the parsed OpenAPI JSON spec."""
        async with httpx.AsyncClient(
            auth=self._httpx_auth(),
            headers=self._auth_headers(),
            timeout=self._timeout,
            follow_redirects=True,
        ) as client:
            response = await client.get(spec_url)
            response.raise_for_status()
            return response.json()

    # ------------------------------------------------------------------
    # Path discovery
    # ------------------------------------------------------------------

    def get_indexable_paths(
        self, spec: dict[str, Any], allowlist: list[str] | None = None, 
        excludelist: list[str] | None = None
    ) -> list[str]:
        """Return GET paths from the spec that yield a 200 response.

        If *allowlist* is provided and non-empty, only paths in that list
        are returned (prefix-matched).
        
        If *excludelist* is provided, paths matching these patterns are excluded.
        """
        paths: dict[str, Any] = spec.get("paths", {})
        result: list[str] = []

        for path, path_item in paths.items():
            if any(path.startswith(prefix) for prefix in _SKIP_PATH_PREFIXES):
                continue
            
            # Check exclusion list
            if excludelist and any(path.startswith(exc) for exc in excludelist):
                logger.debug("Skipping %s — matches exclusion pattern", path)
                continue

            get_op = path_item.get("get")
            if not get_op:
                continue

            # Only include paths that declare a 200 response
            responses = get_op.get("responses", {})
            if "200" not in responses and 200 not in responses:
                continue

            # Skip paths with required parameters (path or query) — we can't enumerate them
            parameters = get_op.get("parameters", []) + path_item.get("parameters", [])
            required_path_params = [
                p for p in parameters 
                if p.get("in") == "path" and p.get("required", True)
            ]
            required_query_params = [
                p for p in parameters 
                if p.get("in") == "query" and p.get("required", True)
            ]
            
            if required_path_params:
                logger.debug("Skipping %s — requires path parameters: %s", 
                           path, [p.get("name") for p in required_path_params])
                continue
            
            if required_query_params:
                logger.debug("Skipping %s — requires query parameters: %s", 
                           path, [p.get("name") for p in required_query_params])
                continue

            result.append(path)

        if allowlist:
            result = [p for p in result if any(p.startswith(a) for a in allowlist)]

        return result

    # ------------------------------------------------------------------
    # Endpoint fetching
    # ------------------------------------------------------------------

    async def fetch_endpoint(
        self,
        base_url: str,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> Any:
        """Call a single GET endpoint and return the parsed JSON response.
        
        Raises:
            httpx.TimeoutException: If request exceeds timeout
            httpx.HTTPStatusError: If response status is 4xx or 5xx
            httpx.RequestError: For network-related errors
            ValueError: If response is not valid JSON
        """
        url = base_url.rstrip("/") + path
        async with httpx.AsyncClient(
            auth=self._httpx_auth(),
            headers=self._auth_headers(),
            timeout=self._timeout,
            follow_redirects=True,
        ) as client:
            try:
                response = await client.get(url, params=params)
                response.raise_for_status()
                return response.json()
            except httpx.TimeoutException as exc:
                logger.debug("Timeout fetching %s (>%ss)", url, self._timeout)
                raise
            except httpx.HTTPStatusError as exc:
                logger.debug(
                    "HTTP error fetching %s: %s %s",
                    url,
                    exc.response.status_code,
                    exc.response.text[:200] if exc.response.text else ""
                )
                raise
            except Exception as exc:
                logger.debug("Error fetching %s: %s", url, exc)
                raise
