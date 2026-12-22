"""Pydantic schemas for Agents, LangGraph Orchestration, Incidents, Approvals, and Response Actions."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AgentResponse(BaseModel):
    """Registered SENTINEL AI agent state and telemetry."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    code: str
    name: str
    description: str
    is_enabled: bool
    status: str
    config_json: dict[str, Any]
    permissions_json: list[str]
    last_run_at: datetime | None
    total_runs: int
    success_count: int
    failure_count: int
    last_error: str | None
    created_at: datetime
    updated_at: datetime


class AgentSettingsUpdate(BaseModel):
    """Admin update for agent toggle and configuration."""

    is_enabled: bool | None = None
    config_json: dict[str, Any] | None = None


class AgentManualRunRequest(BaseModel):
    """Trigger an individual agent cleanly with explicit parameters."""

    application_id: str | None = None
    event_id: str | None = None
    incident_id: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)


class AgentRunResponse(BaseModel):
    """Execution trace entry for an agent invocation."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    agent_id: str
    orchestration_run_id: str | None
    trigger_event_id: str | None
    status: str
    started_at: datetime
    completed_at: datetime | None
    duration_ms: float | None
    input_summary_json: dict[str, Any]
    output_summary_json: dict[str, Any]
    error_message: str | None
    trace_id: str | None


class OrchestrationProcessRequest(BaseModel):
    """Trigger the LangGraph Central Intelligence Engine over an event or payload."""

    application_id: str
    event_id: str | None = None
    prompt_text: str | None = Field(default=None, max_length=64_000)
    response_text: str | None = Field(default=None, max_length=64_000)
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    run_audit: bool = False
    is_demo: bool = False


class OrchestrationProcessResponse(BaseModel):
    """Summary of a full LangGraph Central Intelligence orchestration run."""

    orchestration_run_id: str
    trace_id: str
    agents_executed: list[str]
    highest_risk_score: float
    highest_severity: str
    incident_id: str | None = None
    approval_id: str | None = None
    response_action_id: str | None = None
    trace_steps: list[dict[str, Any]] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class IncidentResponse(BaseModel):
    """Correlated security incident record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    incident_code: str
    title: str
    application_id: str
    threat_id: str | None
    severity: str
    risk_score: float
    status: str
    evidence_json: dict[str, Any]
    investigation_history_json: list[dict[str, Any]]
    recommended_action: str | None
    assigned_to: str | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ResponseActionResponse(BaseModel):
    """Proposed or executed protective response action."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    incident_id: str
    application_id: str
    action_type: str
    target_resource: str
    parameters_json: dict[str, Any]
    rollback_supported: bool
    rollback_data_json: dict[str, Any]
    execution_status: str
    executed_by: str | None
    executed_at: datetime | None
    result_json: dict[str, Any]
    error_message: str | None
    created_at: datetime


class ApprovalResponse(BaseModel):
    """Human-in-the-Loop approval gate entry."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    incident_id: str
    response_action_id: str
    application_id: str
    requesting_agent: str
    proposed_action: str
    action_params_json: dict[str, Any]
    reason: str
    risk_level: str
    status: str
    requested_at: datetime
    expires_at: datetime
    decided_by: str | None
    decided_at: datetime | None
    decision_note: str | None
    created_at: datetime


class ApprovalDecisionRequest(BaseModel):
    """Administrator confirmation or rejection note."""

    decision_note: str = Field(default="", max_length=1000)
    confirm_execution_risk: bool = True


class IncidentInvestigateRequest(BaseModel):
    """Trigger Agent 04 investigation and containment plan generation."""

    preferred_action: Literal["block_pattern", "rate_limit", "isolate_integration"] | None = None
    note: str | None = Field(default=None, max_length=1000)
