"""Application registration and connection endpoints (/api/v1/applications)."""

from __future__ import annotations

import hashlib
import re
import secrets

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.core.config import get_settings
from backend.core.exceptions import ConflictError, NotFoundError
from backend.database.base import utc_now
from backend.database.session import get_db_session
from backend.integrations.connectors import get_connector
from backend.models.entities import Application, Integration, ModelRegistry, User
from backend.schemas.integrations import (
    ApplicationCreate,
    ApplicationDetailResponse,
    ApplicationResponse,
    ApplicationUpdate,
    ConnectIntegrationRequest,
    ConnectIntegrationResponse,
    IntegrationResponse,
    ModelRegistryResponse,
)
from backend.security.auth import get_current_user, require_roles, verify_ipc_token
from backend.security.crypto import CredentialVault
from backend.services.audit_service import record_audit_log

router = APIRouter(prefix="/applications", tags=["applications"])


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug or "ai-application"


def serialize_integration(integration: Integration) -> IntegrationResponse:
    """Convert Integration ORM entity to sanitized IntegrationResponse (no secrets exposed)."""
    cfg = dict(integration.config_json or {})
    has_sdk_key = bool(cfg.pop("sdk_key_hash", None))
    cfg.pop("sdk_key_prefix", None)
    return IntegrationResponse(
        id=integration.id,
        application_id=integration.application_id,
        provider=integration.provider,
        integration_method=integration.integration_method,
        endpoint_url=integration.endpoint_url,
        has_credentials=bool(integration.encrypted_credentials),
        has_sdk_key=has_sdk_key,
        is_enabled=integration.is_enabled,
        health_status=integration.health_status,
        last_checked_at=integration.last_checked_at,
        last_error=integration.last_error,
        config_json=cfg,
        created_at=integration.created_at,
        updated_at=integration.updated_at,
    )


@router.post("", response_model=ApplicationResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_ipc_token)])
async def create_application(
    payload: ApplicationCreate,
    request: Request,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> ApplicationResponse:
    """Register an AI application for SENTINEL AI monitoring and authorized auditing."""
    slug = payload.slug or _slugify(payload.name)
    duplicate = (await db.execute(select(Application).where(Application.slug == slug))).scalar_one_or_none()
    if duplicate is not None:
        raise ConflictError(f"An application with slug '{slug}' already exists.")

    app = Application(
        name=payload.name,
        slug=slug,
        environment=payload.environment,
        app_type=payload.app_type,
        description=payload.description,
        owner=payload.owner or current_user.full_name,
        risk_tier=payload.risk_tier,
        store_raw_prompts=payload.store_raw_prompts,
        is_authorized_for_audit=payload.is_authorized_for_audit,
        status="active",
    )
    db.add(app)
    await db.flush()

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="application.create",
        resource_type="application",
        resource_id=app.id,
        ip_address=request.client.host if request.client else None,
        details={"name": app.name, "slug": app.slug, "environment": app.environment},
    )
    await db.commit()
    await db.refresh(app)
    return ApplicationResponse.model_validate(app)


@router.get("", response_model=list[ApplicationResponse], dependencies=[Depends(verify_ipc_token)])
async def list_applications(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[ApplicationResponse]:
    """List all registered AI applications."""
    rows = (await db.execute(select(Application).order_by(Application.created_at.desc()))).scalars().all()
    return [ApplicationResponse.model_validate(row) for row in rows]


@router.get("/{application_id}", response_model=ApplicationDetailResponse, dependencies=[Depends(verify_ipc_token)])
async def get_application(
    application_id: str,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> ApplicationDetailResponse:
    """Fetch a registered application with its integrations and discovered models."""
    stmt = (
        select(Application)
        .options(selectinload(Application.integrations), selectinload(Application.models))
        .where(Application.id == application_id)
    )
    app = (await db.execute(stmt)).scalar_one_or_none()
    if app is None:
        raise NotFoundError(f"Application '{application_id}' not found.")

    base = ApplicationResponse.model_validate(app)
    return ApplicationDetailResponse(
        **base.model_dump(),
        integrations=[serialize_integration(i) for i in app.integrations],
        models=[ModelRegistryResponse.model_validate(m) for m in app.models],
    )


@router.patch("/{application_id}", response_model=ApplicationResponse, dependencies=[Depends(verify_ipc_token)])
async def update_application(
    application_id: str,
    payload: ApplicationUpdate,
    request: Request,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> ApplicationResponse:
    """Update application configuration or operational status."""
    app = (await db.execute(select(Application).where(Application.id == application_id))).scalar_one_or_none()
    if app is None:
        raise NotFoundError(f"Application '{application_id}' not found.")

    updates = payload.model_dump(exclude_unset=True)
    for field_name, val in updates.items():
        setattr(app, field_name, val)

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="application.update",
        resource_type="application",
        resource_id=app.id,
        ip_address=request.client.host if request.client else None,
        details={"updated_fields": sorted(updates.keys())},
    )
    await db.commit()
    await db.refresh(app)
    return ApplicationResponse.model_validate(app)


@router.delete("/{application_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(verify_ipc_token)])
async def delete_application(
    application_id: str,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db_session),
) -> Response:
    """Remove an application and cascade-delete its integrations."""
    app = (await db.execute(select(Application).where(Application.id == application_id))).scalar_one_or_none()
    if app is None:
        raise NotFoundError(f"Application '{application_id}' not found.")

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="application.delete",
        resource_type="application",
        resource_id=app.id,
        ip_address=request.client.host if request.client else None,
        details={"name": app.name, "slug": app.slug},
    )
    await db.delete(app)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{application_id}/connect", response_model=ConnectIntegrationResponse, dependencies=[Depends(verify_ipc_token)])
async def connect_application_integration(
    application_id: str,
    payload: ConnectIntegrationRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> ConnectIntegrationResponse:
    """Attach and configure a cloud/local AI connector for an application."""
    app = (await db.execute(select(Application).where(Application.id == application_id))).scalar_one_or_none()
    if app is None:
        raise NotFoundError(f"Application '{application_id}' not found.")

    connector = get_connector(payload.provider)
    resolved_endpoint = connector.resolve_endpoint(payload.endpoint_url)

    settings = get_settings()
    vault = CredentialVault(settings)
    encrypted_credentials: str | None = None
    credentials_dict: dict[str, str] = {}
    if payload.api_key:
        credentials_dict = {"api_key": payload.api_key}
        encrypted_credentials = vault.encrypt_json(credentials_dict)

    raw_sdk_key = f"sai_live_{secrets.token_urlsafe(24)}"
    sdk_key_hash = hashlib.sha256(raw_sdk_key.encode("utf-8")).hexdigest()

    config_json = {
        **payload.config,
        "proxy_authorized": payload.proxy_authorized,
        "authorized_monitoring": payload.authorized_monitoring,
        "default_model": payload.default_model,
        "sdk_key_hash": sdk_key_hash,
        "sdk_key_prefix": raw_sdk_key[:14],
    }

    test_summary: dict[str, object] | None = None
    health_status = "configured"
    last_error: str | None = None
    checked_at = None

    if payload.test_on_connect and (credentials_dict or not connector.requires_api_key):
        probe = await connector.test_connection(resolved_endpoint, credentials_dict, config_json)
        health_status = probe.health_status
        last_error = None if probe.reachable else probe.message
        checked_at = utc_now()
        test_summary = {
            "reachable": probe.reachable,
            "health_status": probe.health_status,
            "latency_ms": probe.latency_ms,
            "discovered_models": probe.discovered_models,
            "message": probe.message,
        }

    integration = Integration(
        application_id=app.id,
        provider=payload.provider,
        integration_method=payload.integration_method,
        endpoint_url=resolved_endpoint,
        encrypted_credentials=encrypted_credentials,
        config_json=config_json,
        is_enabled=True,
        health_status=health_status,
        last_checked_at=checked_at,
        last_error=last_error,
    )
    db.add(integration)
    await db.flush()

    if payload.default_model:
        db.add(
            ModelRegistry(
                application_id=app.id,
                integration_id=integration.id,
                provider=payload.provider,
                model_name=payload.default_model,
                deployment_type=connector.deployment_type,
                status="active",
                config_json={},
            )
        )

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="integration.connect",
        resource_type="integration",
        resource_id=integration.id,
        ip_address=request.client.host if request.client else None,
        details={
            "application_id": app.id,
            "provider": payload.provider,
            "integration_method": payload.integration_method,
            "proxy_authorized": payload.proxy_authorized,
        },
    )
    await db.commit()
    await db.refresh(integration)

    return ConnectIntegrationResponse(
        integration=serialize_integration(integration),
        sdk_ingestion_key=raw_sdk_key,
        connection_test=test_summary,
    )
