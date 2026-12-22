"""Security Policies management routes (/api/v1/policies)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.exceptions import NotFoundError
from backend.database.session import get_db_session
from backend.models.entities import SecurityPolicy, User
from backend.schemas.threats import SecurityPolicyResponse, SecurityPolicyUpdate
from backend.security.auth import get_current_user, require_roles, verify_ipc_token
from backend.services.audit_service import record_audit_log

router = APIRouter(prefix="/policies", tags=["security-policies"])


@router.get("", response_model=list[SecurityPolicyResponse], dependencies=[Depends(verify_ipc_token)])
async def list_policies(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[SecurityPolicyResponse]:
    """List configured security policies and risk scoring thresholds."""
    rows = (await db.execute(select(SecurityPolicy).order_by(SecurityPolicy.created_at.asc()))).scalars().all()
    return [SecurityPolicyResponse.model_validate(r) for r in rows]


@router.patch("/{policy_id}", response_model=SecurityPolicyResponse, dependencies=[Depends(verify_ipc_token)])
async def update_policy(
    policy_id: str,
    payload: SecurityPolicyUpdate,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db_session),
) -> SecurityPolicyResponse:
    """Update risk scoring thresholds, retention period, or policy controls (admin only)."""
    policy = (await db.execute(select(SecurityPolicy).where(SecurityPolicy.id == policy_id))).scalar_one_or_none()
    if policy is None:
        raise NotFoundError(f"Security policy '{policy_id}' not found.")

    if payload.is_enabled is not None:
        policy.is_enabled = payload.is_enabled
    if payload.retention_days is not None:
        policy.retention_days = payload.retention_days
    if payload.config_json is not None:
        merged = dict(policy.config_json or {})
        merged.update(payload.config_json)
        policy.config_json = merged
    if payload.risk_thresholds_json is not None:
        merged_rt = dict(policy.risk_thresholds_json or {})
        merged_rt.update(payload.risk_thresholds_json)
        policy.risk_thresholds_json = merged_rt

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="policy.update",
        resource_type="security_policy",
        resource_id=policy.id,
        ip_address=request.client.host if request.client else None,
        details={"name": policy.name},
    )
    await db.commit()
    await db.refresh(policy)
    return SecurityPolicyResponse.model_validate(policy)
