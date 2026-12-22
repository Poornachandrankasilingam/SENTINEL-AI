"""Agent registry management, execution history, and LangGraph orchestration endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.base import AgentExecutionInput, run_agent_tracked
from backend.agents.monitoring.agent import MonitoringAgent
from backend.agents.response.agent import AutonomousResponseAgent
from backend.agents.security_auditor.agent import SecurityAuditorAgent
from backend.agents.threat_detection.agent import ThreatDetectionAgent
from backend.api.ws import ws_manager
from backend.core.exceptions import NotFoundError
from backend.database.session import get_db_session
from backend.models.entities import Agent, AgentRun, User
from backend.orchestration.engine import CentralIntelligenceEngine
from backend.schemas.orchestration import (
    AgentManualRunRequest,
    AgentResponse,
    AgentRunResponse,
    AgentSettingsUpdate,
    OrchestrationProcessRequest,
    OrchestrationProcessResponse,
)
from backend.security.auth import get_current_user, require_roles, verify_ipc_token
from backend.services.audit_service import record_audit_log

router = APIRouter(tags=["agents-orchestration"])


def _resolve_agent_impl(code: str):
    from backend.agents.intelligence.agent import SecurityIntelligenceAgent

    mapping = {
        "agent_01_monitoring": MonitoringAgent,
        "agent_02_threat_detection": ThreatDetectionAgent,
        "agent_03_security_auditor": SecurityAuditorAgent,
        "agent_04_response": AutonomousResponseAgent,
        "agent_05_intelligence": SecurityIntelligenceAgent,
    }
    cls = mapping.get(code)
    if cls is None:
        raise NotFoundError(f"No agent implementation registered for '{code}'.")
    return cls()


@router.get("/agents", response_model=list[AgentResponse], dependencies=[Depends(verify_ipc_token)])
async def list_agents(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[AgentResponse]:
    """List all five SENTINEL AI agents with status, permissions, and execution metrics."""
    rows = (await db.execute(select(Agent).order_by(Agent.code.asc()))).scalars().all()
    return [AgentResponse.model_validate(r) for r in rows]


@router.get("/agents/{agent_id}", response_model=AgentResponse, dependencies=[Depends(verify_ipc_token)])
async def get_agent(
    agent_id: str,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> AgentResponse:
    """Fetch a single agent's details and configuration."""
    row = (await db.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
    if row is None:
        raise NotFoundError(f"Agent '{agent_id}' not found.")
    return AgentResponse.model_validate(row)


@router.patch("/agents/{agent_id}/settings", response_model=AgentResponse, dependencies=[Depends(verify_ipc_token)])
async def update_agent_settings(
    agent_id: str,
    payload: AgentSettingsUpdate,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db_session),
) -> AgentResponse:
    """Enable, disable, or reconfigure an AI agent (admin only)."""
    agent = (await db.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
    if agent is None:
        raise NotFoundError(f"Agent '{agent_id}' not found.")

    if payload.is_enabled is not None:
        agent.is_enabled = payload.is_enabled
        if not payload.is_enabled:
            agent.status = "disabled"
        elif agent.status == "disabled":
            agent.status = "idle"
    if payload.config_json is not None:
        merged = dict(agent.config_json or {})
        merged.update(payload.config_json)
        agent.config_json = merged

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="agent.settings.update",
        resource_type="agent",
        resource_id=agent.id,
        ip_address=request.client.host if request.client else None,
        details={"code": agent.code, "is_enabled": agent.is_enabled},
    )
    await db.commit()
    await db.refresh(agent)
    return AgentResponse.model_validate(agent)


@router.post("/agents/{agent_id}/run", dependencies=[Depends(verify_ipc_token)])
async def trigger_agent_run(
    agent_id: str,
    payload: AgentManualRunRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    """Execute a registered agent manually under least-privilege and timeout guards."""
    agent = (await db.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
    if agent is None:
        raise NotFoundError(f"Agent '{agent_id}' not found.")

    impl = _resolve_agent_impl(agent.code)
    run, output = await run_agent_tracked(
        db,
        impl,
        AgentExecutionInput(
            application_id=payload.application_id,
            event_id=payload.event_id,
            incident_id=payload.incident_id,
            parameters={**payload.parameters, "initiated_by": current_user.id},
        ),
    )

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="agent.manual_run",
        resource_type="agent",
        resource_id=agent.id,
        ip_address=request.client.host if request.client else None,
        details={"code": agent.code, "run_id": run.id},
    )
    await db.commit()
    await ws_manager.broadcast("agent.run.completed", {"agent_code": agent.code, "run_id": run.id})
    return {"run_id": run.id, "output": output.model_dump(mode="json")}


@router.get("/agents/{agent_id}/runs", response_model=list[AgentRunResponse], dependencies=[Depends(verify_ipc_token)])
async def list_agent_runs(
    agent_id: str,
    limit: int = Query(default=30, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[AgentRunResponse]:
    """Fetch recent execution runs and traces for a given agent."""
    rows = (
        await db.execute(
            select(AgentRun).where(AgentRun.agent_id == agent_id).order_by(AgentRun.started_at.desc()).limit(limit)
        )
    ).scalars().all()
    return [AgentRunResponse.model_validate(r) for r in rows]


@router.post("/orchestration/process", response_model=OrchestrationProcessResponse, dependencies=[Depends(verify_ipc_token)])
async def process_via_central_engine(
    payload: OrchestrationProcessRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> OrchestrationProcessResponse:
    """Run the LangGraph Central Intelligence Engine across monitoring, threat, incident, and HITL response planning."""
    engine = CentralIntelligenceEngine(db)
    state = await engine.process(
        application_id=payload.application_id,
        event_id=payload.event_id,
        prompt_text=payload.prompt_text,
        response_text=payload.response_text,
        tool_calls=payload.tool_calls,
        run_audit=payload.run_audit,
        is_demo=payload.is_demo,
    )

    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="orchestration.process",
        resource_type="application",
        resource_id=payload.application_id,
        ip_address=request.client.host if request.client else None,
        details={
            "orchestration_run_id": state.get("orchestration_run_id"),
            "incident_id": state.get("incident_id"),
            "approval_id": state.get("approval_id"),
        },
    )
    await db.commit()

    if state.get("incident_id"):
        await ws_manager.broadcast(
            "incident.created",
            {
                "incident_id": state.get("incident_id"),
                "approval_id": state.get("approval_id"),
                "risk_score": state.get("highest_risk_score", 0.0),
            },
        )

    return OrchestrationProcessResponse(
        orchestration_run_id=state["orchestration_run_id"],
        trace_id=state["trace_id"],
        agents_executed=state.get("agents_executed", []),
        highest_risk_score=float(state.get("highest_risk_score", 0.0)),
        highest_severity=str(state.get("highest_severity", "none")),
        incident_id=state.get("incident_id"),
        approval_id=state.get("approval_id"),
        response_action_id=state.get("response_action_id"),
        trace_steps=state.get("trace_steps", []),
        errors=state.get("errors", []),
    )
