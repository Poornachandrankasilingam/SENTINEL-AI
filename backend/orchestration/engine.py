"""Central Intelligence Engine built with LangGraph StateGraph."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.base import AgentExecutionInput, run_agent_tracked
from backend.agents.monitoring.agent import MonitoringAgent
from backend.agents.response.agent import AutonomousResponseAgent
from backend.agents.security_auditor.agent import SecurityAuditorAgent
from backend.agents.threat_detection.agent import ThreatDetectionAgent
from backend.database.base import new_uuid, utc_now
from backend.models.entities import Incident, Threat


class SentinelGraphState(TypedDict, total=False):
    """Shared typed investigation state across LangGraph nodes."""

    orchestration_run_id: str
    trace_id: str
    application_id: str
    event_id: str | None
    prompt_text: str | None
    response_text: str | None
    tool_calls: list[dict[str, Any]]
    run_audit: bool
    is_demo: bool
    agents_to_run: list[str]
    agents_executed: Annotated[list[str], operator.add]
    trace_steps: Annotated[list[dict[str, Any]], operator.add]
    errors: Annotated[list[str], operator.add]
    threat_ids: list[str]
    highest_risk_score: float
    highest_severity: str
    incident_id: str | None
    approval_id: str | None
    response_action_id: str | None


class CentralIntelligenceEngine:
    """Coordinates SENTINEL AI agents via bounded LangGraph execution and retry handling."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.graph = self._compile_graph()

    def _compile_graph(self):
        builder = StateGraph(SentinelGraphState)
        builder.add_node("route_event", self._route_event_node)
        builder.add_node("monitoring_agent", self._monitoring_node)
        builder.add_node("threat_detection_agent", self._threat_node)
        builder.add_node("correlate_and_respond", self._response_node)
        builder.add_node("security_auditor_agent", self._auditor_node)

        builder.add_edge(START, "route_event")
        builder.add_edge("route_event", "monitoring_agent")
        builder.add_edge("monitoring_agent", "threat_detection_agent")
        builder.add_conditional_edges(
            "threat_detection_agent",
            self._after_threat_router,
            {
                "escalate": "correlate_and_respond",
                "audit": "security_auditor_agent",
                "done": END,
            },
        )
        builder.add_conditional_edges(
            "correlate_and_respond",
            self._after_response_router,
            {
                "audit": "security_auditor_agent",
                "done": END,
            },
        )
        builder.add_edge("security_auditor_agent", END)
        return builder.compile()

    async def _route_event_node(self, state: SentinelGraphState) -> SentinelGraphState:
        agents = ["agent_01_monitoring", "agent_02_threat_detection"]
        if state.get("run_audit"):
            agents.append("agent_03_security_auditor")
        return {
            "agents_to_run": agents,
            "trace_steps": [{"node": "route_event", "planned_agents": agents, "ts": utc_now().isoformat()}],
        }

    async def _monitoring_node(self, state: SentinelGraphState) -> SentinelGraphState:
        try:
            run, out = await run_agent_tracked(
                self.db,
                MonitoringAgent(),
                AgentExecutionInput(
                    application_id=state["application_id"],
                    event_id=state.get("event_id"),
                    orchestration_run_id=state["orchestration_run_id"],
                    trace_id=state["trace_id"],
                    parameters={"window_minutes": 60},
                ),
            )
            return {
                "agents_executed": ["agent_01_monitoring"],
                "trace_steps": [
                    {
                        "node": "monitoring_agent",
                        "run_id": run.id,
                        "alerts_count": len(out.alerts),
                        "summary": out.summary,
                    }
                ],
            }
        except Exception as exc:
            return {
                "errors": [f"agent_01_monitoring: {exc}"],
                "trace_steps": [{"node": "monitoring_agent", "error": str(exc)}],
            }

    async def _threat_node(self, state: SentinelGraphState) -> SentinelGraphState:
        for attempt in range(2):
            try:
                run, out = await run_agent_tracked(
                    self.db,
                    ThreatDetectionAgent(),
                    AgentExecutionInput(
                        application_id=state["application_id"],
                        event_id=state.get("event_id"),
                        orchestration_run_id=state["orchestration_run_id"],
                        trace_id=state["trace_id"],
                        parameters={
                            "prompt_text": state.get("prompt_text"),
                            "response_text": state.get("response_text"),
                            "tool_calls": state.get("tool_calls", []),
                            "is_demo": state.get("is_demo", False),
                        },
                    ),
                )
                return {
                    "agents_executed": ["agent_02_threat_detection"],
                    "threat_ids": list(out.data.get("threat_ids", [])),
                    "highest_risk_score": float(out.metrics.get("highest_risk_score", 0.0)),
                    "highest_severity": str(out.metrics.get("highest_severity", "none")),
                    "trace_steps": [
                        {
                            "node": "threat_detection_agent",
                            "run_id": run.id,
                            "attempt": attempt + 1,
                            "threats_detected": out.findings_count,
                            "highest_risk_score": float(out.metrics.get("highest_risk_score", 0.0)),
                        }
                    ],
                }
            except Exception as exc:
                if attempt == 1:
                    return {
                        "errors": [f"agent_02_threat_detection: {exc}"],
                        "threat_ids": [],
                        "highest_risk_score": 0.0,
                        "highest_severity": "none",
                        "trace_steps": [{"node": "threat_detection_agent", "error": str(exc)}],
                    }
        return {}

    def _after_threat_router(self, state: SentinelGraphState) -> str:
        if state.get("threat_ids") and float(state.get("highest_risk_score", 0.0)) >= 25.0:
            return "escalate"
        if state.get("run_audit"):
            return "audit"
        return "done"

    def _after_response_router(self, state: SentinelGraphState) -> str:
        return "audit" if state.get("run_audit") else "done"

    async def _response_node(self, state: SentinelGraphState) -> SentinelGraphState:
        threat_ids = state.get("threat_ids", [])
        if not threat_ids:
            return {}

        threats = list((await self.db.execute(select(Threat).where(Threat.id.in_(threat_ids)))).scalars().all())
        primary_threat = max(threats, key=lambda t: t.risk_score)

        existing_count = (await self.db.execute(select(func.count()).select_from(Incident))).scalar_one()
        inc_code = f"INC-{utc_now().strftime('%Y%m%d')}-{int(existing_count) + 1:04d}"

        incident = Incident(
            id=new_uuid(),
            incident_code=inc_code,
            title=f"{primary_threat.threat_name} ({len(threats)} correlated signal(s))",
            application_id=state["application_id"],
            threat_id=primary_threat.id,
            severity=primary_threat.severity,
            risk_score=primary_threat.risk_score,
            status="open",
            evidence_json={
                "threat_ids": [t.id for t in threats],
                "primary_rule": (primary_threat.evidence_json or {}).get("rule_id"),
                "orchestration_run_id": state["orchestration_run_id"],
            },
            investigation_history_json=[
                {
                    "timestamp": utc_now().isoformat(),
                    "source": "central_intelligence_engine",
                    "action": "incident_created",
                    "risk_score": primary_threat.risk_score,
                }
            ],
        )
        self.db.add(incident)
        await self.db.flush()

        try:
            run, out = await run_agent_tracked(
                self.db,
                AutonomousResponseAgent(),
                AgentExecutionInput(
                    application_id=state["application_id"],
                    incident_id=incident.id,
                    threat_id=primary_threat.id,
                    orchestration_run_id=state["orchestration_run_id"],
                    trace_id=state["trace_id"],
                ),
            )
            return {
                "agents_executed": ["agent_04_response"],
                "incident_id": incident.id,
                "approval_id": out.data.get("approval_id"),
                "response_action_id": out.data.get("response_action_id"),
                "trace_steps": [
                    {
                        "node": "correlate_and_respond",
                        "run_id": run.id,
                        "incident_id": incident.id,
                        "approval_id": out.data.get("approval_id"),
                    }
                ],
            }
        except Exception as exc:
            return {
                "incident_id": incident.id,
                "errors": [f"agent_04_response: {exc}"],
                "trace_steps": [{"node": "correlate_and_respond", "error": str(exc)}],
            }

    async def _auditor_node(self, state: SentinelGraphState) -> SentinelGraphState:
        try:
            run, out = await run_agent_tracked(
                self.db,
                SecurityAuditorAgent(),
                AgentExecutionInput(
                    application_id=state["application_id"],
                    orchestration_run_id=state["orchestration_run_id"],
                    trace_id=state["trace_id"],
                    parameters={"scan_profile": "standard"},
                ),
            )
            return {
                "agents_executed": ["agent_03_security_auditor"],
                "trace_steps": [
                    {
                        "node": "security_auditor_agent",
                        "run_id": run.id,
                        "findings_count": out.findings_count,
                    }
                ],
            }
        except Exception as exc:
            return {
                "errors": [f"agent_03_security_auditor: {exc}"],
                "trace_steps": [{"node": "security_auditor_agent", "error": str(exc)}],
            }

    async def process(
        self,
        *,
        application_id: str,
        event_id: str | None = None,
        prompt_text: str | None = None,
        response_text: str | None = None,
        tool_calls: list[dict[str, Any]] | None = None,
        run_audit: bool = False,
        is_demo: bool = False,
    ) -> SentinelGraphState:
        """Execute the compiled LangGraph orchestration pipeline."""
        initial_state: SentinelGraphState = {
            "orchestration_run_id": new_uuid(),
            "trace_id": new_uuid(),
            "application_id": application_id,
            "event_id": event_id,
            "prompt_text": prompt_text,
            "response_text": response_text,
            "tool_calls": tool_calls or [],
            "run_audit": run_audit,
            "is_demo": is_demo,
            "agents_executed": [],
            "trace_steps": [],
            "errors": [],
            "threat_ids": [],
            "highest_risk_score": 0.0,
            "highest_severity": "none",
        }
        return await self.graph.ainvoke(initial_state)
