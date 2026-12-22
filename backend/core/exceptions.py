"""Structured exception hierarchy and FastAPI handlers for SENTINEL AI."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class SentinelError(Exception):
    """Base domain exception mapped cleanly to HTTP error responses."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "SENTINEL_ERROR",
        status_code: int = 400,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        self.details = details


class AuthenticationError(SentinelError):
    """Raised when local IPC or user authentication fails."""

    def __init__(self, message: str = "Authentication required", details: Any = None) -> None:
        super().__init__(message, error_code="AUTHENTICATION_FAILED", status_code=401, details=details)


class AuthorizationError(SentinelError):
    """Raised when the authenticated identity lacks required permissions."""

    def __init__(self, message: str = "Insufficient permissions", details: Any = None) -> None:
        super().__init__(message, error_code="FORBIDDEN", status_code=403, details=details)


class NotFoundError(SentinelError):
    """Raised when a requested resource does not exist."""

    def __init__(self, message: str = "Resource not found", details: Any = None) -> None:
        super().__init__(message, error_code="NOT_FOUND", status_code=404, details=details)


class ConflictError(SentinelError):
    """Raised on conflicting state (e.g., duplicate slug or already initialized)."""

    def __init__(self, message: str = "Resource conflict", details: Any = None) -> None:
        super().__init__(message, error_code="CONFLICT", status_code=409, details=details)


class RateLimitError(SentinelError):
    """Raised when request rate limits are exceeded."""

    def __init__(self, message: str = "Rate limit exceeded", details: Any = None) -> None:
        super().__init__(message, error_code="RATE_LIMITED", status_code=429, details=details)


def _error_payload(request: Request, error_code: str, message: str, details: Any = None) -> dict[str, Any]:
    request_id = getattr(request.state, "request_id", None)
    return {
        "error_code": error_code,
        "message": message,
        "details": details,
        "request_id": request_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Attach structured exception handlers to the FastAPI application."""

    @app.exception_handler(SentinelError)
    async def sentinel_error_handler(request: Request, exc: SentinelError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(request, exc.error_code, exc.message, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        sanitized_errors = [
            {
                "loc": list(err.get("loc", [])),
                "msg": err.get("msg", "Invalid value"),
                "type": err.get("type", "value_error"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=_error_payload(request, "VALIDATION_ERROR", "Request validation failed", sanitized_errors),
        )

    @app.exception_handler(HTTPException)
    async def http_error_handler(request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(request, f"HTTP_{exc.status_code}", str(exc.detail)),
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content=_error_payload(request, "INTERNAL_ERROR", "An internal server error occurred"),
        )
