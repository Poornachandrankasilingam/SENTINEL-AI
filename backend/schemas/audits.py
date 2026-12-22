"""Pydantic schemas for Security Audits (Agent 03) and Vulnerability Management."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ScanProfileType = Literal["standard", "deep", "dependency"]
VulnerabilityStatusType = Literal["open", "acknowledged", "in_progress", "resolved", "false_positive"]


class AuditStartRequest(BaseModel):
    """Request to initiate an authorized security posture audit."""

    application_id: str
    scan_profile: ScanProfileType = "standard"


class AuditRunResponse(BaseModel):
    """Persisted security audit run record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    application_id: str
    initiated_by: str | None
    scan_profile: str
    status: str
    findings_count: int
    summary_json: dict[str, Any]
    started_at: datetime
    completed_at: datetime | None
    created_at: datetime


class VulnerabilityResponse(BaseModel):
    """Persisted security finding / vulnerability."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    application_id: str
    audit_run_id: str | None
    scanner_source: str
    rule_id: str
    title: str
    category: str
    severity: str
    description: str
    remediation: str
    status: str
    evidence_json: dict[str, Any]
    detected_at: datetime
    resolved_at: datetime | None
    created_at: datetime


class VulnerabilityUpdateRequest(BaseModel):
    """Update vulnerability remediation status."""

    status: VulnerabilityStatusType
    remediation_note: str | None = Field(default=None, max_length=1000)


class AuditStartResponse(BaseModel):
    """Combined response when launching a security audit."""

    audit_run: AuditRunResponse
    findings: list[VulnerabilityResponse]
    adapter_statuses: dict[str, Any]
