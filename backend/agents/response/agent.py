"""Agent 04 — Autonomous Response Agent (HITL-gated containment planner)."""

from __future__ import annotations

import hashlib
import json
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.base import AgentExecutionInput, AgentExecutionOutput, BaseSentinelAgent
from backend.core.config import get_settings
from backend.core.exceptions import NotFoundError
from backend.database.base import new_uuid, utc_now
from backend.models.entities import (
    Agent,
    Approval,
    Incident,
    Integration,
    MonitoringEvent,
    ResponseAction,
    SecurityPolicy,
    Threat,
)


def compute_approval_verification_hash(
    *,
    approval_id: str,
    response_action_id: str,
    action_type: str,
    target_resource: str,
    parameters: dict[str, Any],
    decided_by: str | None = None,
) -> str:
    """Compute tamper-evident SHA-256 hash binding approval state to action parameters."""
    canonical = json.dumps(
        {
            "approval_id": approval_id,
            "response_action_id": response_action_id,
            "action_type": action_type,
            "target_resource": target_resource,
            "parameters": parameters,
            "decided_by": decided_by,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class AutonomousResponseAgent(BaseSentinelAgent):
    """Correlates incident context and proposes HITL-gated containment plans (never auto-executes)."""

    agent_code = "agent_04_response"
    required_permissions = ("read:incidents", "read:threats", "write:approvals", "execute:approved_actions")

    async def execute(
        self,
        db: AsyncSession,
        agent_record: Agent,
        payload: AgentExecutionInput,
    ) -> AgentExecutionOutput:
        incident_id = payload.incident_id
        if not incident_id:
            raise ValueError("incident_id is required for AutonomousResponseAgent.")

        incident = (await db.execute(select(Incident).where(Incident.id == incident_id))).scalar_one_or_none()
        if incident is None:
            raise NotFoundError(f"Incident '{incident_id}' not found.")

        threat: Threat | None = None
        if incident.threat_id:
            threat = (await db.execute(select(Threat).where(Threat.id == incident.threat_id))).scalar_one_or_none()

        recent_events = list(
            (
                await db.execute(
                    select(MonitoringEvent)
                    .where(MonitoringEvent.application_id == incident.application_id)
                    .order_by(MonitoringEvent.timestamp.desc())
                    .limit(10)
                )
            )
            .scalars()
            .all()
        )

        integrations = list(
            (
                await db.execute(
                    select(Integration).where(
                        Integration.application_id == incident.application_id,
                        Integration.is_enabled.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )

        # Determine containment proposal strictly using allowlisted action types
        preferred = payload.parameters.get("preferred_action")
        if preferred in {"block_pattern", "rate_limit", "isolate_integration"}:
            action_type = str(preferred)
        elif incident.severity == "critical" and integrations:
            action_type = "isolate_integration"
        elif threat and threat.threat_type in {"prompt_injection", "jailbreak", "sensitive_data_exposure"}:
            action_type = "block_pattern"
        else:
            action_type = "rate_limit"

        if action_type == "isolate_integration" and integrations:
            target_resource = f"integration:{integrations[0].id}"
            action_params: dict[str, Any] = {
                "integration_id": integrations[0].id,
                "provider": integrations[0].provider,
                "reason": "Isolate active integration pending security review.",
            }
            rollback_supported = True
        elif action_type == "block_pattern":
            indicator = (
                (threat.evidence_json or {}).get("matched_indicator")
                if threat
                else "suspicious-prompt-pattern"
            )
            target_resource = f"application:{incident.application_id}"
            action_params = {
                "application_id": incident.application_id,
                "rule_id": (threat.evidence_json or {}).get("rule_id", "MANUAL-RULE") if threat else "MANUAL-RULE",
                "pattern_signature": str(indicator or "suspicious-pattern")[:120],
            }
            rollback_supported = True
        else:
            action_type = "rate_limit"
            target_resource = f"application:{incident.application_id}"
            action_params = {
                "application_id": incident.application_id,
                "max_requests_per_minute": 20,
                "burst_limit": 5,
            }
            rollback_supported = True

        # Check if a pending approval already exists for this incident & action
        existing_pending = (
            await db.execute(
                select(Approval).where(
                    Approval.incident_id == incident.id,
                    Approval.status == "pending",
                )
            )
        ).scalar_one_or_none()

        history = list(incident.investigation_history_json or [])
        history.append(
            {
                "timestamp": utc_now().isoformat(),
                "agent": self.agent_code,
                "correlated_events_checked": len(recent_events),
                "proposed_action": action_type,
                "target_resource": target_resource,
                "note": payload.parameters.get("note") or "Correlated incident evidence and generated HITL containment plan.",
            }
        )
        incident.investigation_history_json = history
        if incident.status == "open":
            incident.status = "investigating"
        incident.recommended_action = f"{action_type} -> {target_resource}"

        if existing_pending is not None:
            await db.flush()
            return AgentExecutionOutput(
                agent_code=self.agent_code,
                status="completed",
                summary=f"Correlated {len(recent_events)} events for {incident.incident_code}; existing pending approval retained.",
                findings_count=1,
                data={
                    "incident_id": incident.id,
                    "approval_id": existing_pending.id,
                    "response_action_id": existing_pending.response_action_id,
                    "proposed_action": existing_pending.proposed_action,
                    "requires_human_approval": True,
                },
            )

        # Resolve approval TTL from policy or settings
        settings = get_settings()
        policy = (
            await db.execute(
                select(SecurityPolicy).where(SecurityPolicy.is_enabled.is_(True), SecurityPolicy.policy_type == "global")
            )
        ).scalar_one_or_none()
        ttl_minutes = int(
            (policy.config_json or {}).get("approval_ttl_minutes", settings.approval_ttl_minutes)
            if policy
            else settings.approval_ttl_minutes
        )
        expires_at = utc_now() + timedelta(minutes=ttl_minutes)

        action_id = new_uuid()
        approval_id = new_uuid()

        response_action = ResponseAction(
            id=action_id,
            incident_id=incident.id,
            application_id=incident.application_id,
            action_type=action_type,
            target_resource=target_resource,
            parameters_json=action_params,
            rollback_supported=rollback_supported,
            rollback_data_json={},
            execution_status="awaiting_approval",
        )
        db.add(response_action)
        await db.flush()

        verification_hash = compute_approval_verification_hash(
            approval_id=approval_id,
            response_action_id=action_id,
            action_type=action_type,
            target_resource=target_resource,
            parameters=action_params,
            decided_by=None,
        )

        approval = Approval(
            id=approval_id,
            incident_id=incident.id,
            response_action_id=action_id,
            application_id=incident.application_id,
            requesting_agent=self.agent_code,
            proposed_action=action_type,
            action_params_json=action_params,
            reason=(
                f"Containment recommendation for {incident.incident_code} "
                f"({incident.severity.upper()}, risk={incident.risk_score}): {incident.title}"
            ),
            risk_level=incident.severity,
            status="pending",
            requested_at=utc_now(),
            expires_at=expires_at,
            verification_hash=verification_hash,
        )
        db.add(approval)
        await db.flush()

        return AgentExecutionOutput(
            agent_code=self.agent_code,
            status="completed",
            summary=(
                f"Generated containment plan '{action_type}' for {incident.incident_code}; "
                f"awaiting administrator approval (expires in {ttl_minutes}m)."
            ),
            findings_count=1,
            data={
                "incident_id": incident.id,
                "approval_id": approval.id,
                "response_action_id": response_action.id,
                "proposed_action": action_type,
                "requires_human_approval": True,
                "expires_at": expires_at.isoformat(),
            },
        )
