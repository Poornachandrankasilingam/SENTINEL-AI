"""Tamper-evident audit log recording service."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.database.base import new_uuid, utc_now
from backend.models.entities import AuditLog


def compute_audit_hash(payload: dict[str, Any]) -> str:
    """Compute SHA-256 digest over canonical audit event fields."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def record_audit_log(
    db: AsyncSession,
    *,
    actor_type: str,
    actor_id: str,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    outcome: str = "success",
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Persist an immutable audit log entry with integrity hash."""
    created_at = utc_now()
    entry_id = new_uuid()
    details_payload = details or {}
    integrity_hash = compute_audit_hash(
        {
            "id": entry_id,
            "actor_type": actor_type,
            "actor_id": actor_id,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "outcome": outcome,
            "ip_address": ip_address,
            "details": details_payload,
            "created_at": created_at.isoformat(),
        }
    )
    entry = AuditLog(
        id=entry_id,
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        ip_address=ip_address,
        details_json=details_payload,
        integrity_hash=integrity_hash,
        created_at=created_at,
    )
    db.add(entry)
    await db.flush()
    return entry
