"""Security Audit and Vulnerability Management endpoints (/api/v1/audits, /api/v1/vulnerabilities)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.base import AgentExecutionInput, run_agent_tracked
from backend.agents.security_auditor.agent import SecurityAuditorAgent
from backend.api.ws import ws_manager
from backend.core.exceptions import NotFoundError
from backend.database.base import utc_now
from backend.database.session import get_db_session
from backend.models.entities import AuditRun, User, Vulnerability
from backend.schemas.audits import (
    AuditRunResponse,
    AuditStartRequest,
    AuditStartResponse,
    VulnerabilityResponse,
    VulnerabilityUpdateRequest,
)
from backend.security.auth import get_current_user, require_roles, verify_ipc_token
from backend.services.audit_service import record_audit_log

router = APIRouter(tags=["security-audits"])


@router.post("/audits/start", response_model=AuditStartResponse, dependencies=[Depends(verify_ipc_token)])
async def start_security_audit(
    payload: AuditStartRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> AuditStartResponse:
    """Run Agent 03 (AI Security Auditor) on an explicitly authorized AI application."""
    try:
        run, output = await run_agent_tracked(
            db,
            SecurityAuditorAgent(),
            AgentExecutionInput(
                application_id=payload.application_id,
                parameters={"scan_profile": payload.scan_profile, "initiated_by": current_user.id},
            ),
        )
    except Exception as exc:
        await record_audit_log(
            db,
            actor_type="user",
            actor_id=current_user.id,
            action="audit.start",
            resource_type="application",
            resource_id=payload.application_id,
            outcome="failure",
            ip_address=request.client.host if request.client else None,
            details={"scan_profile": payload.scan_profile, "reason": str(exc)},
        )
        await db.commit()
        raise

    audit_run_id = output.data["audit_run_id"]
    audit_run = (await db.execute(select(AuditRun).where(AuditRun.id == audit_run_id))).scalar_one()
    vuln_ids = output.data.get("vulnerability_ids", [])
    vulns: list[Vulnerability] = []
    if vuln_ids:
        vulns = list((await db.execute(select(Vulnerability).where(Vulnerability.id.in_(vuln_ids)))).scalars().all())

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="audit.start",
        resource_type="audit_run",
        resource_id=audit_run.id,
        ip_address=request.client.host if request.client else None,
        details={"agent_run_id": run.id, "findings_count": len(vulns), "scan_profile": payload.scan_profile},
    )
    await db.commit()
    await db.refresh(audit_run)

    await ws_manager.broadcast(
        "audit.completed",
        {"audit_run_id": audit_run.id, "application_id": audit_run.application_id, "findings_count": len(vulns)},
    )

    return AuditStartResponse(
        audit_run=AuditRunResponse.model_validate(audit_run),
        findings=[VulnerabilityResponse.model_validate(v) for v in vulns],
        adapter_statuses=output.data.get("adapter_statuses", {}),
    )


@router.get("/audits", response_model=list[AuditRunResponse], dependencies=[Depends(verify_ipc_token)])
async def list_audits(
    application_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[AuditRunResponse]:
    """List security audit scan history."""
    stmt = select(AuditRun).order_by(AuditRun.started_at.desc())
    if application_id:
        stmt = stmt.where(AuditRun.application_id == application_id)
    rows = (await db.execute(stmt.limit(limit))).scalars().all()
    return [AuditRunResponse.model_validate(r) for r in rows]


@router.get("/vulnerabilities", response_model=list[VulnerabilityResponse], dependencies=[Depends(verify_ipc_token)])
async def list_vulnerabilities(
    application_id: str | None = None,
    severity: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[VulnerabilityResponse]:
    """List security vulnerability findings across authorized applications."""
    stmt = select(Vulnerability).order_by(Vulnerability.detected_at.desc())
    if application_id:
        stmt = stmt.where(Vulnerability.application_id == application_id)
    if severity:
        stmt = stmt.where(Vulnerability.severity == severity)
    if status_filter:
        stmt = stmt.where(Vulnerability.status == status_filter)
    rows = (await db.execute(stmt.limit(limit))).scalars().all()
    return [VulnerabilityResponse.model_validate(r) for r in rows]


@router.get("/vulnerabilities/{vulnerability_id}", response_model=VulnerabilityResponse, dependencies=[Depends(verify_ipc_token)])
async def get_vulnerability(
    vulnerability_id: str,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> VulnerabilityResponse:
    """Get a single vulnerability finding."""
    row = (await db.execute(select(Vulnerability).where(Vulnerability.id == vulnerability_id))).scalar_one_or_none()
    if row is None:
        raise NotFoundError(f"Vulnerability '{vulnerability_id}' not found.")
    return VulnerabilityResponse.model_validate(row)


@router.patch("/vulnerabilities/{vulnerability_id}", response_model=VulnerabilityResponse, dependencies=[Depends(verify_ipc_token)])
async def update_vulnerability(
    vulnerability_id: str,
    payload: VulnerabilityUpdateRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> VulnerabilityResponse:
    """Update vulnerability lifecycle status (open, acknowledged, in_progress, resolved, false_positive)."""
    vuln = (await db.execute(select(Vulnerability).where(Vulnerability.id == vulnerability_id))).scalar_one_or_none()
    if vuln is None:
        raise NotFoundError(f"Vulnerability '{vulnerability_id}' not found.")

    vuln.status = payload.status
    if payload.status in {"resolved", "false_positive"}:
        vuln.resolved_at = utc_now()
    else:
        vuln.resolved_at = None

    if payload.remediation_note:
        evidence = dict(vuln.evidence_json or {})
        evidence["remediation_note"] = payload.remediation_note
        vuln.evidence_json = evidence

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="vulnerability.update",
        resource_type="vulnerability",
        resource_id=vuln.id,
        ip_address=request.client.host if request.client else None,
        details={"status": vuln.status},
    )
    await db.commit()
    await db.refresh(vuln)
    return VulnerabilityResponse.model_validate(vuln)
