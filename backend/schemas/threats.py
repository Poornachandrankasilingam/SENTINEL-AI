"""Pydantic schemas for Threat Detection (Agent 02) and Security Policies."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ThreatAnalyzeRequest(BaseModel):
    """Input payload for analyzing a request/response or stored monitoring event."""

    application_id: str
    event_id: str | None = None
    prompt_text: str | None = Field(default=None, max_length=64_000)
    response_text: str | None = Field(default=None, max_length=64_000)
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    request_metadata: dict[str, Any] = Field(default_factory=dict)
    is_demo: bool = False


class ThreatResponse(BaseModel):
    """Persisted threat detection record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    application_id: str
    event_id: str | None
    threat_name: str
    threat_type: str
    category: str
    severity: str
    severity_score: float
    impact_score: float
    confidence_score: float
    exposure_score: float
    risk_score: float
    scoring_version: str
    status: str
    detection_method: str
    evidence_json: dict[str, Any]
    recommendations_json: list[str]
    is_demo: bool
    detected_at: datetime
    created_at: datetime


class ThreatAnalyzeResponse(BaseModel):
    """Result of Agent 02 threat detection evaluation."""

    run_id: str
    analyzed_application_id: str
    threats_detected: int
    highest_risk_score: float
    highest_severity: str
    threats: list[ThreatResponse]
    summary: str


class SecurityPolicyResponse(BaseModel):
    """Security policy & risk threshold configuration."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str
    policy_type: str
    is_enabled: bool
    config_json: dict[str, Any]
    risk_thresholds_json: dict[str, Any]
    retention_days: int
    created_at: datetime
    updated_at: datetime


class SecurityPolicyUpdate(BaseModel):
    """Admin update for risk thresholds and policy parameters."""

    is_enabled: bool | None = None
    retention_days: int | None = Field(default=None, ge=1, le=3650)
    config_json: dict[str, Any] | None = None
    risk_thresholds_json: dict[str, Any] | None = None
