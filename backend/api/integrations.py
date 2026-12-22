"""Integration Manager REST routes (/api/v1/integrations)."""

from __future__ import annotations

import hashlib
import secrets

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.applications import serialize_integration
from backend.core.config import get_settings
from backend.core.exceptions import NotFoundError
from backend.database.base import utc_now
from backend.database.session import get_db_session
from backend.integrations.connectors import get_connector, list_connector_catalog
from backend.models.entities import Integration, ModelRegistry, User
from backend.schemas.integrations import (
    ConnectionTestResponse,
    ConnectorCatalogEntry,
    IntegrationResponse,
    IntegrationUpdateRequest,
)
from backend.security.auth import get_current_user, require_roles, verify_ipc_token
from backend.security.crypto import CredentialVault
from backend.services.audit_service import record_audit_log

router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get("/catalog", response_model=list[ConnectorCatalogEntry], dependencies=[Depends(verify_ipc_token)])
async def get_connector_catalog(_: User = Depends(get_current_user)) -> list[ConnectorCatalogEntry]:
    """Return all supported cloud and local AI provider connectors."""
    return [ConnectorCatalogEntry(**entry) for entry in list_connector_catalog()]


@router.get("", response_model=list[IntegrationResponse], dependencies=[Depends(verify_ipc_token)])
async def list_integrations(
    application_id: str | None = None,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[IntegrationResponse]:
    """List configured provider integrations, optionally filtered by application."""
    stmt = select(Integration).order_by(Integration.created_at.desc())
    if application_id:
        stmt = stmt.where(Integration.application_id == application_id)
    rows = (await db.execute(stmt)).scalars().all()
    return [serialize_integration(row) for row in rows]


@router.get("/{integration_id}", response_model=IntegrationResponse, dependencies=[Depends(verify_ipc_token)])
async def get_integration(
    integration_id: str,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> IntegrationResponse:
    """Retrieve a single sanitized integration."""
    row = (await db.execute(select(Integration).where(Integration.id == integration_id))).scalar_one_or_none()
    if row is None:
        raise NotFoundError(f"Integration '{integration_id}' not found.")
    return serialize_integration(row)


@router.patch("/{integration_id}", response_model=IntegrationResponse, dependencies=[Depends(verify_ipc_token)])
async def update_integration(
    integration_id: str,
    payload: IntegrationUpdateRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> IntegrationResponse:
    """Update integration endpoint, credentials, method, or proxy authorization."""
    integration = (await db.execute(select(Integration).where(Integration.id == integration_id))).scalar_one_or_none()
    if integration is None:
        raise NotFoundError(f"Integration '{integration_id}' not found.")

    connector = get_connector(integration.provider)
    if payload.endpoint_url is not None:
        integration.endpoint_url = connector.resolve_endpoint(payload.endpoint_url)
    if payload.integration_method is not None:
        integration.integration_method = payload.integration_method
    if payload.api_key is not None:
        vault = CredentialVault(get_settings())
        integration.encrypted_credentials = vault.encrypt_json({"api_key": payload.api_key})

    cfg = dict(integration.config_json or {})
    if payload.config:
        for k, v in payload.config.items():
            if k not in {"sdk_key_hash", "sdk_key_prefix"}:
                cfg[k] = v
    if payload.proxy_authorized is not None:
        cfg["proxy_authorized"] = payload.proxy_authorized
    integration.config_json = cfg

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="integration.update",
        resource_type="integration",
        resource_id=integration.id,
        ip_address=request.client.host if request.client else None,
        details={"provider": integration.provider},
    )
    await db.commit()
    await db.refresh(integration)
    return serialize_integration(integration)


@router.post("/{integration_id}/test", response_model=ConnectionTestResponse, dependencies=[Depends(verify_ipc_token)])
async def test_integration_connection(
    integration_id: str,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> ConnectionTestResponse:
    """Test real connectivity against the configured cloud or local provider endpoint."""
    integration = (await db.execute(select(Integration).where(Integration.id == integration_id))).scalar_one_or_none()
    if integration is None:
        raise NotFoundError(f"Integration '{integration_id}' not found.")

    connector = get_connector(integration.provider)
    credentials = {}
    if integration.encrypted_credentials:
        credentials = CredentialVault(get_settings()).decrypt_json(integration.encrypted_credentials)

    probe = await connector.test_connection(integration.endpoint_url, credentials, integration.config_json or {})
    integration.health_status = probe.health_status
    integration.last_checked_at = utc_now()
    integration.last_error = None if probe.reachable else probe.message

    # Register any newly discovered models if none exist yet for that model name
    for model_name in probe.discovered_models[:10]:
        existing = (
            await db.execute(
                select(ModelRegistry).where(
                    ModelRegistry.application_id == integration.application_id,
                    ModelRegistry.provider == integration.provider,
                    ModelRegistry.model_name == model_name,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            db.add(
                ModelRegistry(
                    application_id=integration.application_id,
                    integration_id=integration.id,
                    provider=integration.provider,
                    model_name=model_name,
                    deployment_type=connector.deployment_type,
                    status="active",
                    config_json={},
                )
            )

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="integration.test",
        resource_type="integration",
        resource_id=integration.id,
        outcome="success" if probe.reachable else "failure",
        details={"health_status": probe.health_status, "latency_ms": probe.latency_ms},
    )
    await db.commit()

    return ConnectionTestResponse(
        integration_id=integration.id,
        provider=integration.provider,
        reachable=probe.reachable,
        health_status=probe.health_status,
        latency_ms=probe.latency_ms,
        discovered_models=probe.discovered_models,
        message=probe.message,
    )


@router.post("/{integration_id}/enable", response_model=IntegrationResponse, dependencies=[Depends(verify_ipc_token)])
async def enable_integration(
    integration_id: str,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> IntegrationResponse:
    """Enable monitoring for an integration."""
    integration = (await db.execute(select(Integration).where(Integration.id == integration_id))).scalar_one_or_none()
    if integration is None:
        raise NotFoundError(f"Integration '{integration_id}' not found.")

    integration.is_enabled = True
    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="integration.enable",
        resource_type="integration",
        resource_id=integration.id,
    )
    await db.commit()
    await db.refresh(integration)
    return serialize_integration(integration)


@router.post("/{integration_id}/disable", response_model=IntegrationResponse, dependencies=[Depends(verify_ipc_token)])
async def disable_integration(
    integration_id: str,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> IntegrationResponse:
    """Disable monitoring and proxy access for an integration."""
    integration = (await db.execute(select(Integration).where(Integration.id == integration_id))).scalar_one_or_none()
    if integration is None:
        raise NotFoundError(f"Integration '{integration_id}' not found.")

    integration.is_enabled = False
    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="integration.disable",
        resource_type="integration",
        resource_id=integration.id,
    )
    await db.commit()
    await db.refresh(integration)
    return serialize_integration(integration)


@router.post("/{integration_id}/rotate-key", dependencies=[Depends(verify_ipc_token)])
async def rotate_sdk_key(
    integration_id: str,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    """Generate a new SDK ingestion key and invalidate the previous key hash."""
    integration = (await db.execute(select(Integration).where(Integration.id == integration_id))).scalar_one_or_none()
    if integration is None:
        raise NotFoundError(f"Integration '{integration_id}' not found.")

    raw_sdk_key = f"sai_live_{secrets.token_urlsafe(24)}"
    cfg = dict(integration.config_json or {})
    cfg["sdk_key_hash"] = hashlib.sha256(raw_sdk_key.encode("utf-8")).hexdigest()
    cfg["sdk_key_prefix"] = raw_sdk_key[:14]
    integration.config_json = cfg

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="integration.rotate_sdk_key",
        resource_type="integration",
        resource_id=integration.id,
    )
    await db.commit()
    return {"integration_id": integration.id, "sdk_ingestion_key": raw_sdk_key}


@router.delete("/{integration_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(verify_ipc_token)])
async def delete_integration(
    integration_id: str,
    current_user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db_session),
) -> Response:
    """Delete an integration permanently."""
    integration = (await db.execute(select(Integration).where(Integration.id == integration_id))).scalar_one_or_none()
    if integration is None:
        raise NotFoundError(f"Integration '{integration_id}' not found.")

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="integration.delete",
        resource_type="integration",
        resource_id=integration.id,
        details={"provider": integration.provider, "application_id": integration.application_id},
    )
    await db.delete(integration)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
