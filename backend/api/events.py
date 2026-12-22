"""Event ingestion, monitoring event query, and authorized proxy routes."""

from __future__ import annotations

import hashlib
import hmac
from datetime import datetime

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import get_settings
from backend.core.exceptions import AuthenticationError, AuthorizationError, NotFoundError
from backend.database.session import get_db_session
from backend.integrations.connectors import get_connector
from backend.models.entities import Integration, MonitoringEvent, User
from backend.schemas.events import (
    AuthorizedProxyRequest,
    AuthorizedProxyResponse,
    EventIngestResponse,
    MonitoringEventResponse,
    NormalizedEventBatchIn,
    NormalizedEventIn,
)
from backend.security.auth import decode_access_token, get_active_ipc_token, get_current_user, require_roles, verify_ipc_token
from backend.security.crypto import CredentialVault
from backend.services.ingestion_service import broadcast_ingested_events, ingest_monitoring_event

router = APIRouter(tags=["monitoring-events"])
_BEARER = HTTPBearer(auto_error=False)


async def _authenticate_ingestion(
    db: AsyncSession,
    *,
    x_sentinel_app_key: str | None,
    x_sentinel_token: str | None,
    credentials: HTTPAuthorizationCredentials | None,
) -> tuple[str | None, str | None]:
    """Authenticate either an SDK ingestion key OR a desktop IPC + JWT user session."""
    if x_sentinel_app_key:
        key_hash = hashlib.sha256(x_sentinel_app_key.encode("utf-8")).hexdigest()
        integrations = (await db.execute(select(Integration).where(Integration.is_enabled.is_(True)))).scalars().all()
        for integration in integrations:
            stored_hash = (integration.config_json or {}).get("sdk_key_hash")
            if stored_hash and hmac.compare_digest(str(stored_hash), key_hash):
                return integration.application_id, integration.id
        raise AuthenticationError("Invalid or disabled SDK ingestion key.")

    expected_ipc = get_active_ipc_token()
    if expected_ipc is not None:
        if not x_sentinel_token or not hmac.compare_digest(x_sentinel_token, expected_ipc):
            raise AuthenticationError("Missing valid X-Sentinel-Token or X-Sentinel-App-Key.")

    if credentials is None or not credentials.credentials:
        raise AuthenticationError("Bearer token or X-Sentinel-App-Key is required.")
    payload = decode_access_token(credentials.credentials)
    user = (await db.execute(select(User).where(User.id == payload["sub"]))).scalar_one_or_none()
    if user is None or not user.is_active:
        raise AuthenticationError("User account is inactive.")
    return None, None


@router.post("/events/ingest", response_model=EventIngestResponse)
async def ingest_single_event(
    payload: NormalizedEventIn,
    x_sentinel_app_key: str | None = Header(default=None, alias="X-Sentinel-App-Key"),
    x_sentinel_token: str | None = Header(default=None, alias="X-Sentinel-Token"),
    credentials: HTTPAuthorizationCredentials | None = Depends(_BEARER),
    db: AsyncSession = Depends(get_db_session),
) -> EventIngestResponse:
    """Ingest a single normalized AI monitoring event from an SDK, proxy, or local console."""
    app_id, integration_id = await _authenticate_ingestion(
        db,
        x_sentinel_app_key=x_sentinel_app_key,
        x_sentinel_token=x_sentinel_token,
        credentials=credentials,
    )
    event = await ingest_monitoring_event(
        db,
        payload,
        resolved_application_id=app_id,
        resolved_integration_id=integration_id,
    )
    await db.commit()
    await db.refresh(event)
    await broadcast_ingested_events([event])

    return EventIngestResponse(
        ingested_count=1,
        event_ids=[event.id],
        application_id=event.application_id,
    )


@router.post("/events/ingest/batch", response_model=EventIngestResponse)
async def ingest_batch_events(
    payload: NormalizedEventBatchIn,
    x_sentinel_app_key: str | None = Header(default=None, alias="X-Sentinel-App-Key"),
    x_sentinel_token: str | None = Header(default=None, alias="X-Sentinel-Token"),
    credentials: HTTPAuthorizationCredentials | None = Depends(_BEARER),
    db: AsyncSession = Depends(get_db_session),
) -> EventIngestResponse:
    """Ingest up to 100 normalized AI monitoring events in a single batch."""
    app_id, integration_id = await _authenticate_ingestion(
        db,
        x_sentinel_app_key=x_sentinel_app_key,
        x_sentinel_token=x_sentinel_token,
        credentials=credentials,
    )
    created: list[MonitoringEvent] = []
    for item in payload.events:
        created.append(
            await ingest_monitoring_event(
                db,
                item,
                resolved_application_id=app_id,
                resolved_integration_id=integration_id,
            )
        )
    await db.commit()
    for ev in created:
        await db.refresh(ev)
    await broadcast_ingested_events(created)

    return EventIngestResponse(
        ingested_count=len(created),
        event_ids=[ev.id for ev in created],
        application_id=created[0].application_id,
    )


@router.get("/events", response_model=list[MonitoringEventResponse], dependencies=[Depends(verify_ipc_token)])
async def list_events(
    application_id: str | None = None,
    provider: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[MonitoringEventResponse]:
    """Query monitored AI events with application, provider, status, and date filters."""
    stmt = select(MonitoringEvent).order_by(MonitoringEvent.timestamp.desc())
    if application_id:
        stmt = stmt.where(MonitoringEvent.application_id == application_id)
    if provider:
        stmt = stmt.where(MonitoringEvent.provider == provider)
    if status_filter:
        stmt = stmt.where(MonitoringEvent.status == status_filter)
    if start_date:
        stmt = stmt.where(MonitoringEvent.timestamp >= start_date)
    if end_date:
        stmt = stmt.where(MonitoringEvent.timestamp <= end_date)

    rows = (await db.execute(stmt.offset(offset).limit(limit))).scalars().all()
    return [MonitoringEventResponse.model_validate(r) for r in rows]


@router.get("/events/{event_id}", response_model=MonitoringEventResponse, dependencies=[Depends(verify_ipc_token)])
async def get_event(
    event_id: str,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> MonitoringEventResponse:
    """Retrieve details for a specific monitored event."""
    row = (await db.execute(select(MonitoringEvent).where(MonitoringEvent.id == event_id))).scalar_one_or_none()
    if row is None:
        raise NotFoundError(f"Monitoring event '{event_id}' not found.")
    return MonitoringEventResponse.model_validate(row)


@router.post("/proxy/{integration_id}/invoke", response_model=AuthorizedProxyResponse, dependencies=[Depends(verify_ipc_token)])
async def authorized_proxy_invoke(
    integration_id: str,
    payload: AuthorizedProxyRequest,
    request: Request,
    _: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> AuthorizedProxyResponse:
    """Optional authorized monitoring proxy forwarding traffic ONLY for explicitly authorized integrations."""
    integration = (await db.execute(select(Integration).where(Integration.id == integration_id))).scalar_one_or_none()
    if integration is None:
        raise NotFoundError(f"Integration '{integration_id}' not found.")
    if not integration.is_enabled:
        raise AuthorizationError("Integration is disabled; proxy monitoring refused.")

    cfg = integration.config_json or {}
    if not cfg.get("proxy_authorized", False):
        raise AuthorizationError(
            "Proxy monitoring is not authorized for this integration. Enable 'proxy_authorized' first."
        )

    connector = get_connector(integration.provider)
    credentials = {}
    if integration.encrypted_credentials:
        credentials = CredentialVault(get_settings()).decrypt_json(integration.encrypted_credentials)

    result = await connector.invoke_proxy(
        integration.endpoint_url,
        credentials,
        cfg,
        payload.model_dump(),
    )

    prompt_preview_text = " | ".join(m.get("content", "") for m in payload.messages if m.get("content"))
    event = await ingest_monitoring_event(
        db,
        NormalizedEventIn(
            application_id=integration.application_id,
            integration_id=integration.id,
            event_type="proxy_request",
            provider=integration.provider,
            model_name=payload.model_name,
            status="success" if 200 <= result.status_code < 300 else "error",
            status_code=result.status_code,
            latency_ms=result.latency_ms,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            total_tokens=result.total_tokens,
            prompt_text=prompt_preview_text,
            response_text=result.response_text,
            metadata={**payload.metadata, "via_proxy": True, "source_ip": request.client.host if request.client else None},
        ),
        resolved_application_id=integration.application_id,
        resolved_integration_id=integration.id,
    )
    await db.commit()
    await db.refresh(event)
    await broadcast_ingested_events([event])

    return AuthorizedProxyResponse(
        event_id=event.id,
        provider=integration.provider,
        model_name=payload.model_name,
        latency_ms=result.latency_ms,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        total_tokens=result.total_tokens,
        response_text=result.response_text,
        raw_provider_status=result.status_code,
    )
