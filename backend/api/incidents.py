"""Incident Management endpoints (/api/v1/incidents/*)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.base import AgentExecutionInput, run_agent_tracked
from backend.agents.response.agent import AutonomousResponseAgent
from backend.api.ws import ws_manager
from backend.core.exceptions import NotFoundError
from backend.database.session import get_db_session
from backend.models.entities import Incident, User
from backend.schemas.orchestration import IncidentInvestigateRequest, IncidentResponse
from backend.security.auth import get_current_user, require_roles, verify_ipc_token
from backend.services.audit_service import record_audit_log

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.get("", response_model=list[IncidentResponse], dependencies=[Depends(verify_ipc_token)])
async def list_incidents(
    application_id: str | None = None,
    severity: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[IncidentResponse]:
    """List correlated security incidents newest-first."""
    stmt = select(Incident).order_by(Incident.created_at.desc())
    if application_id:
        stmt = stmt.where(Incident.application_id == application_id)
    if severity:
        stmt = stmt.where(Incident.severity == severity)
    if status_filter:
        stmt = stmt.where(Incident.status == status_filter)
    rows = (await db.execute(stmt.limit(limit))).scalars().all()
    return [IncidentResponse.model_validate(r) for r in rows]


@router.get("/{incident_id}", response_model=IncidentResponse, dependencies=[Depends(verify_ipc_token)])
async def get_incident(
    incident_id: str,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> IncidentResponse:
    """Get full details and investigation history for a security incident."""
    row = (await db.execute(select(Incident).where(Incident.id == incident_id))).scalar_one_or_none()
    if row is None:
        raise NotFoundError(f"Incident '{incident_id}' not found.")
    return IncidentResponse.model_validate(row)


@router.post("/{incident_id}/investigate", dependencies=[Depends(verify_ipc_token)])
async def investigate_incident(
    incident_id: str,
    payload: IncidentInvestigateRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    """Invoke Agent 04 to correlate incident context and propose a HITL-gated containment plan."""
    incident = (await db.execute(select(Incident).where(Incident.id == incident_id))).scalar_one_or_none()
    if incident is None:
        raise NotFoundError(f"Incident '{incident_id}' not found.")

    run, out = await run_agent_tracked(
        db,
        AutonomousResponseAgent(),
        AgentExecutionInput(
            application_id=incident.application_id,
            incident_id=incident.id,
            threat_id=incident.threat_id,
            parameters={
                "preferred_action": payload.preferred_action,
                "note": payload.note,
                "initiated_by": current_user.id,
            },
        ),
    )

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="incident.investigate",
        resource_type="incident",
        resource_id=incident.id,
        ip_address=request.client.host if request.client else None,
        details={"run_id": run.id, "approval_id": out.data.get("approval_id")},
    )
    await db.commit()
    await db.refresh(incident)

    await ws_manager.broadcast(
        "approval.requested",
        {"incident_id": incident.id, "approval_id": out.data.get("approval_id")},
    )
    return {
        "incident": IncidentResponse.model_validate(incident).model_dump(mode="json"),
        "agent_output": out.model_dump(mode="json"),
    }
