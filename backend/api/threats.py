"""Threat detection API endpoints (/api/v1/threats/*)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.base import AgentExecutionInput, run_agent_tracked
from backend.agents.threat_detection.agent import ThreatDetectionAgent
from backend.api.ws import ws_manager
from backend.core.exceptions import NotFoundError
from backend.database.session import get_db_session
from backend.models.entities import Threat, User
from backend.schemas.threats import ThreatAnalyzeRequest, ThreatAnalyzeResponse, ThreatResponse
from backend.security.auth import get_current_user, require_roles, verify_ipc_token
from backend.services.audit_service import record_audit_log

router = APIRouter(prefix="/threats", tags=["threats"])


@router.post("/analyze", response_model=ThreatAnalyzeResponse, dependencies=[Depends(verify_ipc_token)])
async def analyze_threats(
    payload: ThreatAnalyzeRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> ThreatAnalyzeResponse:
    """Run Agent 02 (Threat Detection Agent) and persist scored threats."""
    run, output = await run_agent_tracked(
        db,
        ThreatDetectionAgent(),
        AgentExecutionInput(
            application_id=payload.application_id,
            event_id=payload.event_id,
            parameters={
                "prompt_text": payload.prompt_text,
                "response_text": payload.response_text,
                "tool_calls": payload.tool_calls,
                "request_metadata": payload.request_metadata,
                "is_demo": payload.is_demo,
            },
        ),
    )

    threat_ids = output.data.get("threat_ids", [])
    threats: list[Threat] = []
    if threat_ids:
        threats = list((await db.execute(select(Threat).where(Threat.id.in_(threat_ids)))).scalars().all())

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="threat.analyze",
        resource_type="application",
        resource_id=payload.application_id,
        ip_address=request.client.host if request.client else None,
        details={"run_id": run.id, "threats_detected": len(threats)},
    )
    await db.commit()

    for t in threats:
        await ws_manager.broadcast(
            "threat.detected",
            {
                "id": t.id,
                "application_id": t.application_id,
                "threat_name": t.threat_name,
                "severity": t.severity,
                "risk_score": t.risk_score,
            },
        )

    return ThreatAnalyzeResponse(
        run_id=run.id,
        analyzed_application_id=payload.application_id,
        threats_detected=len(threats),
        highest_risk_score=float(output.metrics.get("highest_risk_score", 0.0)),
        highest_severity=str(output.metrics.get("highest_severity", "none")),
        threats=[ThreatResponse.model_validate(t) for t in threats],
        summary=output.summary,
    )


@router.get("", response_model=list[ThreatResponse], dependencies=[Depends(verify_ipc_token)])
async def list_threats(
    application_id: str | None = None,
    severity: str | None = None,
    threat_type: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[ThreatResponse]:
    """List detected threats ordered newest-first."""
    stmt = select(Threat).order_by(Threat.detected_at.desc())
    if application_id:
        stmt = stmt.where(Threat.application_id == application_id)
    if severity:
        stmt = stmt.where(Threat.severity == severity)
    if threat_type:
        stmt = stmt.where(Threat.threat_type == threat_type)
    if status_filter:
        stmt = stmt.where(Threat.status == status_filter)
    rows = (await db.execute(stmt.limit(limit))).scalars().all()
    return [ThreatResponse.model_validate(r) for r in rows]


@router.get("/{threat_id}", response_model=ThreatResponse, dependencies=[Depends(verify_ipc_token)])
async def get_threat(
    threat_id: str,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> ThreatResponse:
    """Get detailed threat evidence and risk factors."""
    row = (await db.execute(select(Threat).where(Threat.id == threat_id))).scalar_one_or_none()
    if row is None:
        raise NotFoundError(f"Threat '{threat_id}' not found.")
    return ThreatResponse.model_validate(row)


@router.post("/{threat_id}/investigate", response_model=ThreatResponse, dependencies=[Depends(verify_ipc_token)])
async def investigate_threat(
    threat_id: str,
    request: Request,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> ThreatResponse:
    """Transition a threat into active investigation status."""
    threat = (await db.execute(select(Threat).where(Threat.id == threat_id))).scalar_one_or_none()
    if threat is None:
        raise NotFoundError(f"Threat '{threat_id}' not found.")

    threat.status = "investigating"
    evidence = dict(threat.evidence_json or {})
    evidence["investigated_by"] = current_user.username
    threat.evidence_json = evidence

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="threat.investigate",
        resource_type="threat",
        resource_id=threat.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(threat)
    return ThreatResponse.model_validate(threat)
