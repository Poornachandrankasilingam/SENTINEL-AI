"""FastAPI application entrypoint for SENTINEL AI sidecar."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from backend.api import agents as agents_router
from backend.api import applications as applications_router
from backend.api import approvals as approvals_router
from backend.api import audits as audits_router
from backend.api import auth as auth_router
from backend.api import dashboard as dashboard_router
from backend.api import events as events_router
from backend.api import health as health_router
from backend.api import incidents as incidents_router
from backend.api import integrations as integrations_router
from backend.api import metrics as metrics_router
from backend.api import policies as policies_router
from backend.api import reports as reports_router
from backend.api import threats as threats_router
from backend.api import ws as ws_router
from backend.core.config import Settings, get_settings, set_settings_override
from backend.core.exceptions import register_exception_handlers
from backend.core.logging import close_logging, configure_logging
from backend.database.session import get_db_manager, reset_db_manager
from backend.security.auth import get_active_ipc_token, reset_ephemeral_ipc_token
from backend.security.rate_limit import SlidingWindowRateLimiter
from backend.services.bootstrap_service import ensure_system_defaults


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize logging, database tables, and system registry defaults."""
    settings = get_settings()
    logger = configure_logging(log_dir=settings.resolved_data_dir / "logs")
    get_active_ipc_token()

    db_manager = get_db_manager()
    await db_manager.create_tables()
    async with db_manager.session_factory() as session:
        await ensure_system_defaults(session)

    logger.info("SENTINEL AI backend started on %s:%s", settings.host, settings.port)
    try:
        yield
    finally:
        await db_manager.dispose()
        logger.info("SENTINEL AI backend shutdown complete")
        close_logging()


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Create configured FastAPI instance."""
    if settings_override is not None:
        set_settings_override(settings_override)
        reset_ephemeral_ipc_token()
        reset_db_manager(settings_override)

    settings = settings_override or get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/api/docs" if settings.environment != "production" else None,
        redoc_url=None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$",
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Sentinel-Token", "X-Sentinel-App-Key", "X-Request-ID"],
    )
    app.add_middleware(
        SlidingWindowRateLimiter,
        max_requests=settings.rate_limit_requests,
        window_seconds=settings.rate_limit_window_seconds,
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        return response

    register_exception_handlers(app)

    api_v1 = APIRouter(prefix=settings.api_prefix)
    api_v1.include_router(health_router.router)
    api_v1.include_router(auth_router.router)
    api_v1.include_router(applications_router.router)
    api_v1.include_router(integrations_router.router)
    api_v1.include_router(events_router.router)
    api_v1.include_router(metrics_router.router)
    api_v1.include_router(threats_router.router)
    api_v1.include_router(audits_router.router)
    api_v1.include_router(agents_router.router)
    api_v1.include_router(incidents_router.router)
    api_v1.include_router(approvals_router.router)
    api_v1.include_router(reports_router.router)
    api_v1.include_router(policies_router.router)
    api_v1.include_router(dashboard_router.router)
    api_v1.include_router(ws_router.router)
    app.include_router(api_v1)

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    cfg = get_settings()
    uvicorn.run("backend.main:app", host=cfg.host, port=cfg.port, log_level="info")
