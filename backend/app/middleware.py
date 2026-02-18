"""FastAPI middleware — request ID tracing and global exception handling."""

from __future__ import annotations

import uuid
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.domain.exceptions import (
    DocumentNotFound,
    DomainError,
    IndexingAlreadyRunning,
    VaultAlreadyExists,
    VaultNotFound,
)

logger = structlog.stdlib.get_logger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"

_DOMAIN_STATUS_MAP: dict[type[DomainError], int] = {
    VaultNotFound: 404,
    DocumentNotFound: 404,
    VaultAlreadyExists: 409,
    IndexingAlreadyRunning: 409,
}


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Attach a unique request ID to every request for distributed tracing."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        request_id = request.headers.get(REQUEST_ID_HEADER, str(uuid.uuid4()))
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        logger.info(
            "request_started",
            method=request.method,
            path=request.url.path,
        )

        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request_id

        logger.info(
            "request_completed",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
        )
        return response


def _error_body(
    status: int, detail: str, request_id: str | None = None
) -> dict[str, Any]:
    body: dict[str, Any] = {"error": detail, "status": status}
    if request_id:
        body["request_id"] = request_id
    return body


async def _domain_exception_handler(request: Request, exc: DomainError) -> JSONResponse:
    status = _DOMAIN_STATUS_MAP.get(type(exc), 400)
    request_id = request.headers.get(REQUEST_ID_HEADER)
    logger.warning("domain_error", error=str(exc), status=status)
    return JSONResponse(
        status_code=status,
        content=_error_body(status, str(exc), request_id),
    )


async def _validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    request_id = request.headers.get(REQUEST_ID_HEADER)
    details = exc.errors()
    logger.warning("validation_error", errors=details)
    return JSONResponse(
        status_code=422,
        content={
            "error": "Validation error",
            "status": 422,
            "detail": details,
            **({"request_id": request_id} if request_id else {}),
        },
    )


async def _unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    request_id = request.headers.get(REQUEST_ID_HEADER)
    logger.exception("unhandled_error", error=str(exc))
    return JSONResponse(
        status_code=500,
        content=_error_body(500, "Internal server error", request_id),
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers on the FastAPI app."""
    app.add_exception_handler(
        DomainError, _domain_exception_handler  # type: ignore[arg-type]
    )
    app.add_exception_handler(
        RequestValidationError,  # type: ignore[arg-type]
        _validation_exception_handler,
    )
    app.add_exception_handler(Exception, _unhandled_exception_handler)
