"""Dashboard aggregation endpoints backed by real database queries."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import get_settings
from backend.database.session import get_db_session
from backend.models.entities import (
    Agent,
    Application,
    Approval,
    Incident,
    ModelRegistry,
    MonitoringEvent,
    Threat,
    User,
    Vulnerability,
)
from backend.schemas.system import DashboardOverviewResponse
from backend.security.auth import get_current_user, verify_ipc_token

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/overview", response_model=DashboardOverviewResponse, dependencies=[Depends(verify_ipc_token)])
async def dashboard_overview(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> DashboardOverviewResponse:
    """Return live aggregate statistics from persisted SENTINEL AI tables."""
    settings = get_settings()

    total_apps = (await db.execute(select(func.count()).select_from(Application))).scalar_one()
    active_models = (
        await db.execute(select(func.count()).select_from(ModelRegistry).where(ModelRegistry.status == "active"))
    ).scalar_one()
    total_requests = (await db.execute(select(func.count()).select_from(MonitoringEvent))).scalar_one()
    detected_threats = (await db.execute(select(func.count()).select_from(Threat))).scalar_one()
    critical_incidents = (
        await db.execute(
            select(func.count())
            .select_from(Incident)
            .where(Incident.severity == "critical", Incident.status.in_(["open", "investigating"]))
        )
    ).scalar_one()
    open_vulns = (
        await db.execute(
            select(func.count())
            .select_from(Vulnerability)
            .where(Vulnerability.status.in_(["open", "acknowledged", "in_progress"]))
        )
    ).scalar_one()
    pending_approvals = (
        await db.execute(select(func.count()).select_from(Approval).where(Approval.status == "pending"))
    ).scalar_one()
    avg_latency = (await db.execute(select(func.coalesce(func.avg(MonitoringEvent.latency_ms), 0.0)))).scalar_one()

    agents = (await db.execute(select(Agent).order_by(Agent.code.asc()))).scalars().all()
    agent_status_summary = [
        {
            "id": a.id,
            "code": a.code,
            "name": a.name,
            "status": a.status,
            "is_enabled": a.is_enabled,
            "total_runs": a.total_runs,
            "last_run_at": a.last_run_at.isoformat() if a.last_run_at else None,
        }
        for a in agents
    ]

    sev_rows = (await db.execute(select(Threat.severity, func.count()).group_by(Threat.severity))).all()
    severity_dist = {"low": 0, "medium": 0, "high": 0, "critical": 0}
    for sev, count in sev_rows:
        key = str(sev).lower()
        if key in severity_dist:
            severity_dist[key] = int(count)

    recent_events_rows = (
        await db.execute(select(MonitoringEvent).order_by(MonitoringEvent.timestamp.desc()).limit(10))
    ).scalars().all()
    recent_events = [
        {
            "id": ev.id,
            "application_id": ev.application_id,
            "provider": ev.provider,
            "model_name": ev.model_name,
            "status": ev.status,
            "latency_ms": ev.latency_ms,
            "total_tokens": ev.total_tokens,
            "timestamp": ev.timestamp.isoformat(),
        }
        for ev in recent_events_rows
    ]

    recent_inc_rows = (
        await db.execute(select(Incident).order_by(Incident.created_at.desc()).limit(8))
    ).scalars().all()
    recent_incidents = [
        {
            "id": inc.id,
            "incident_code": inc.incident_code,
            "title": inc.title,
            "severity": inc.severity,
            "risk_score": inc.risk_score,
            "status": inc.status,
            "created_at": inc.created_at.isoformat(),
        }
        for inc in recent_inc_rows
    ]

    return DashboardOverviewResponse(
        total_applications=int(total_apps),
        active_models=int(active_models),
        total_monitored_requests=int(total_requests),
        detected_threats=int(detected_threats),
        critical_incidents=int(critical_incidents),
        open_vulnerabilities=int(open_vulns),
        pending_approvals=int(pending_approvals),
        average_latency_ms=round(float(avg_latency or 0.0), 2),
        agent_status_summary=agent_status_summary,
        severity_distribution=severity_dist,
        recent_events=recent_events,
        recent_incidents=recent_incidents,
        demo_mode=settings.demo_mode,
    )


@router.get("/threats", dependencies=[Depends(verify_ipc_token)])
async def dashboard_threats(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    """Threat analytics breakdown for dashboard charts."""
    by_severity = (await db.execute(select(Threat.severity, func.count()).group_by(Threat.severity))).all()
    by_type = (await db.execute(select(Threat.threat_type, func.count()).group_by(Threat.threat_type))).all()
    recent = (await db.execute(select(Threat).order_by(Threat.detected_at.desc()).limit(10))).scalars().all()
    return {
        "by_severity": {str(k): int(v) for k, v in by_severity},
        "by_type": {str(k): int(v) for k, v in by_type},
        "recent_threats": [
            {
                "id": t.id,
                "threat_name": t.threat_name,
                "severity": t.severity,
                "risk_score": t.risk_score,
                "detected_at": t.detected_at.isoformat(),
            }
            for t in recent
        ],
    }


@router.get("/agents", dependencies=[Depends(verify_ipc_token)])
async def dashboard_agents(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    """Agent execution summary for dashboard activity feed."""
    agents = (await db.execute(select(Agent).order_by(Agent.code.asc()))).scalars().all()
    return {
        "agents": [
            {
                "id": a.id,
                "code": a.code,
                "name": a.name,
                "status": a.status,
                "is_enabled": a.is_enabled,
                "total_runs": a.total_runs,
                "success_count": a.success_count,
                "failure_count": a.failure_count,
                "last_run_at": a.last_run_at.isoformat() if a.last_run_at else None,
            }
            for a in agents
        ]
    }
