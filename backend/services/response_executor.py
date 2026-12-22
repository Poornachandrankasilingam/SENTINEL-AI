"""Verified Human-in-the-Loop approval enforcement and response execution service."""

from __future__ import annotations

import hmac
from datetime import timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.response.agent import compute_approval_verification_hash
from backend.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from backend.database.base import utc_now
from backend.models.entities import (
    Application,
    Approval,
    Incident,
    Integration,
    ResponseAction,
    SecurityPolicy,
    User,
)
from backend.services.audit_service import record_audit_log


def _aware(dt):
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


async def expire_stale_approvals(db: AsyncSession) -> int:
    """Automatically transition pending approvals whose TTL elapsed into 'expired'."""
    now = utc_now()
    rows = (await db.execute(select(Approval).where(Approval.status == "pending"))).scalars().all()
    expired_count = 0
    for row in rows:
        if _aware(row.expires_at) <= now:
            row.status = "expired"
            action = (
                await db.execute(select(ResponseAction).where(ResponseAction.id == row.response_action_id))
            ).scalar_one_or_none()
            if action and action.execution_status == "awaiting_approval":
                action.execution_status = "expired"
            expired_count += 1
    if expired_count:
        await db.flush()
    return expired_count


async def approve_action(
    db: AsyncSession,
    *,
    approval_id: str,
    admin_user: User,
    decision_note: str,
    ip_address: str | None = None,
) -> Approval:
    """Approve a pending containment proposal after verifying administrator identity and expiration."""
    await expire_stale_approvals(db)
    approval = (await db.execute(select(Approval).where(Approval.id == approval_id))).scalar_one_or_none()
    if approval is None:
        raise NotFoundError(f"Approval '{approval_id}' not found.")

    if approval.status == "expired" or _aware(approval.expires_at) <= utc_now():
        approval.status = "expired"
        await db.commit()
        raise ConflictError("Approval request has expired and can no longer be approved.")

    if approval.status != "pending":
        raise ConflictError(f"Approval is already in status '{approval.status}'.")

    action = (
        await db.execute(select(ResponseAction).where(ResponseAction.id == approval.response_action_id))
    ).scalar_one_or_none()
    if action is None:
        raise NotFoundError("Linked response action no longer exists.")

    approval.status = "approved"
    approval.decided_by = admin_user.id
    approval.decided_at = utc_now()
    approval.decision_note = decision_note or "Approved by administrator."
    approval.verification_hash = compute_approval_verification_hash(
        approval_id=approval.id,
        response_action_id=action.id,
        action_type=action.action_type,
        target_resource=action.target_resource,
        parameters=action.parameters_json or {},
        decided_by=admin_user.id,
    )
    action.execution_status = "approved"

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=admin_user.id,
        action="approval.approve",
        resource_type="approval",
        resource_id=approval.id,
        ip_address=ip_address,
        details={
            "response_action_id": action.id,
            "proposed_action": approval.proposed_action,
            "decision_note": approval.decision_note,
        },
    )
    await db.flush()
    return approval


async def reject_action(
    db: AsyncSession,
    *,
    approval_id: str,
    admin_user: User,
    decision_note: str,
    ip_address: str | None = None,
) -> Approval:
    """Reject a pending containment proposal and mark its action rejected."""
    await expire_stale_approvals(db)
    approval = (await db.execute(select(Approval).where(Approval.id == approval_id))).scalar_one_or_none()
    if approval is None:
        raise NotFoundError(f"Approval '{approval_id}' not found.")

    if approval.status != "pending":
        raise ConflictError(f"Cannot reject approval in status '{approval.status}'.")

    action = (
        await db.execute(select(ResponseAction).where(ResponseAction.id == approval.response_action_id))
    ).scalar_one_or_none()
    if action is not None:
        action.execution_status = "rejected"

    approval.status = "rejected"
    approval.decided_by = admin_user.id
    approval.decided_at = utc_now()
    approval.decision_note = decision_note or "Rejected by administrator."

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=admin_user.id,
        action="approval.reject",
        resource_type="approval",
        resource_id=approval.id,
        ip_address=ip_address,
        details={"response_action_id": approval.response_action_id, "reason": approval.decision_note},
    )
    await db.flush()
    return approval


async def execute_verified_response(
    db: AsyncSession,
    *,
    response_action_id: str,
    executor_user: User,
    ip_address: str | None = None,
) -> ResponseAction:
    """Execute a protective action ONLY after verifying approval, expiry, RBAC, hash, and policy."""
    await expire_stale_approvals(db)

    action = (
        await db.execute(select(ResponseAction).where(ResponseAction.id == response_action_id))
    ).scalar_one_or_none()
    if action is None:
        raise NotFoundError(f"Response action '{response_action_id}' not found.")

    approval = (
        await db.execute(select(Approval).where(Approval.response_action_id == action.id))
    ).scalar_one_or_none()
    if approval is None:
        raise AuthorizationError("Execution blocked: no HITL approval record exists for this action.")

    if approval.status == "expired" or _aware(approval.expires_at) <= utc_now():
        approval.status = "expired"
        action.execution_status = "expired"
        await record_audit_log(
            db,
            actor_type="user",
            actor_id=executor_user.id,
            action="response.execute",
            resource_type="response_action",
            resource_id=action.id,
            outcome="failure",
            ip_address=ip_address,
            details={"reason": "Approval expired"},
        )
        await db.commit()
        raise AuthorizationError("Execution blocked: approval has expired.")

    if approval.status != "approved" or not approval.decided_by:
        await record_audit_log(
            db,
            actor_type="user",
            actor_id=executor_user.id,
            action="response.execute",
            resource_type="response_action",
            resource_id=action.id,
            outcome="failure",
            ip_address=ip_address,
            details={"reason": f"Approval status is '{approval.status}'"},
        )
        await db.commit()
        raise AuthorizationError(f"Execution blocked: approval status is '{approval.status}', not 'approved'.")

    if action.execution_status == "executed":
        raise ConflictError("Response action has already been executed.")

    # Verify deciding user is an active admin
    approver = (await db.execute(select(User).where(User.id == approval.decided_by))).scalar_one_or_none()
    if approver is None or not approver.is_active or approver.role != "admin":
        raise AuthorizationError("Execution blocked: approving identity is invalid or lacks admin role.")

    # Verify cryptographic binding between approval & action parameters
    expected_hash = compute_approval_verification_hash(
        approval_id=approval.id,
        response_action_id=action.id,
        action_type=action.action_type,
        target_resource=action.target_resource,
        parameters=action.parameters_json or {},
        decided_by=approval.decided_by,
    )
    if not hmac.compare_digest(expected_hash, approval.verification_hash):
        raise AuthorizationError("Execution blocked: approval parameter verification hash mismatch.")

    # Verify global policy allows the action type
    policy = (
        await db.execute(
            select(SecurityPolicy).where(SecurityPolicy.is_enabled.is_(True), SecurityPolicy.policy_type == "global")
        )
    ).scalar_one_or_none()
    allowed_actions = set(
        (policy.config_json or {}).get("allowed_response_actions", ["block_pattern", "rate_limit", "isolate_integration"])
        if policy
        else ["block_pattern", "rate_limit", "isolate_integration"]
    )
    if action.action_type not in allowed_actions:
        raise AuthorizationError(f"Execution blocked: policy disallows action type '{action.action_type}'.")

    # Perform authorized containment action & capture rollback metadata
    params = dict(action.parameters_json or {})
    rollback_data: dict[str, Any] = {}
    result_summary: dict[str, Any] = {"action_type": action.action_type}

    if action.action_type == "isolate_integration":
        integration_id = params.get("integration_id")
        integration = (
            await db.execute(select(Integration).where(Integration.id == integration_id))
        ).scalar_one_or_none()
        if integration is None:
            raise NotFoundError(f"Target integration '{integration_id}' not found.")
        rollback_data = {"integration_id": integration.id, "previous_is_enabled": integration.is_enabled}
        integration.is_enabled = False
        integration.health_status = "isolated"
        result_summary["isolated_integration_id"] = integration.id

    elif action.action_type in {"block_pattern", "rate_limit"}:
        app = (await db.execute(select(Application).where(Application.id == action.application_id))).scalar_one_or_none()
        if app is None:
            raise NotFoundError(f"Target application '{action.application_id}' not found.")
        if policy is None:
            raise NotFoundError("Global security policy not found.")

        cfg = dict(policy.config_json or {})
        if action.action_type == "block_pattern":
            blocked = list(cfg.get("blocked_patterns", []))
            rollback_data = {"policy_id": policy.id, "previous_blocked_patterns": list(blocked)}
            blocked.append(
                {
                    "application_id": app.id,
                    "rule_id": params.get("rule_id"),
                    "pattern_signature": params.get("pattern_signature"),
                    "applied_at": utc_now().isoformat(),
                }
            )
            cfg["blocked_patterns"] = blocked
            result_summary["blocked_patterns_count"] = len(blocked)
        else:
            limits = dict(cfg.get("application_rate_limits", {}))
            rollback_data = {"policy_id": policy.id, "previous_application_rate_limits": dict(limits)}
            limits[app.id] = {
                "max_requests_per_minute": params.get("max_requests_per_minute", 20),
                "burst_limit": params.get("burst_limit", 5),
                "applied_at": utc_now().isoformat(),
            }
            cfg["application_rate_limits"] = limits
            result_summary["applied_rate_limit"] = limits[app.id]

        policy.config_json = cfg

    action.rollback_data_json = rollback_data
    action.execution_status = "executed"
    action.executed_by = executor_user.id
    action.executed_at = utc_now()
    action.result_json = result_summary

    incident = (await db.execute(select(Incident).where(Incident.id == action.incident_id))).scalar_one_or_none()
    if incident is not None:
        incident.status = "contained"
        history = list(incident.investigation_history_json or [])
        history.append(
            {
                "timestamp": utc_now().isoformat(),
                "actor": executor_user.username,
                "action": "response_executed",
                "action_type": action.action_type,
                "approval_id": approval.id,
            }
        )
        incident.investigation_history_json = history

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=executor_user.id,
        action="response.execute",
        resource_type="response_action",
        resource_id=action.id,
        ip_address=ip_address,
        details={
            "approval_id": approval.id,
            "action_type": action.action_type,
            "target_resource": action.target_resource,
        },
    )
    await db.flush()
    return action


async def rollback_response_action(
    db: AsyncSession,
    *,
    response_action_id: str,
    admin_user: User,
    ip_address: str | None = None,
) -> ResponseAction:
    """Roll back an executed response action using stored rollback_data_json."""
    action = (
        await db.execute(select(ResponseAction).where(ResponseAction.id == response_action_id))
    ).scalar_one_or_none()
    if action is None:
        raise NotFoundError(f"Response action '{response_action_id}' not found.")
    if action.execution_status != "executed" or not action.rollback_supported:
        raise ConflictError("Rollback is only supported for previously executed reversible actions.")

    rb = dict(action.rollback_data_json or {})
    if action.action_type == "isolate_integration":
        integration = (
            await db.execute(select(Integration).where(Integration.id == rb.get("integration_id")))
        ).scalar_one_or_none()
        if integration is not None:
            integration.is_enabled = bool(rb.get("previous_is_enabled", True))
            integration.health_status = "configured"
    elif action.action_type in {"block_pattern", "rate_limit"}:
        policy = (
            await db.execute(select(SecurityPolicy).where(SecurityPolicy.id == rb.get("policy_id")))
        ).scalar_one_or_none()
        if policy is not None:
            cfg = dict(policy.config_json or {})
            if action.action_type == "block_pattern":
                cfg["blocked_patterns"] = rb.get("previous_blocked_patterns", [])
            else:
                cfg["application_rate_limits"] = rb.get("previous_application_rate_limits", {})
            policy.config_json = cfg

    action.execution_status = "rolled_back"
    await record_audit_log(
        db,
        actor_type="user",
        actor_id=admin_user.id,
        action="response.rollback",
        resource_type="response_action",
        resource_id=action.id,
        ip_address=ip_address,
        details={"action_type": action.action_type},
    )
    await db.flush()
    return action
