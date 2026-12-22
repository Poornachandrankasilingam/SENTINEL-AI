"""Pydantic schemas for Security Intelligence and Report Generation (Agent 05)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ReportType = Literal[
    "daily_security",
    "weekly_security",
    "threat_summary",
    "vulnerability_report",
    "agent_performance",
    "application_health",
]
ReportFormatType = Literal["pdf", "csv"]


class ReportGenerateRequest(BaseModel):
    """Request to generate a downloadable PDF or CSV security report."""

    report_type: ReportType = "daily_security"
    format: ReportFormatType = "pdf"
    period_days: int = Field(default=7, ge=1, le=365)
    title: str | None = Field(default=None, max_length=200)


class ReportResponse(BaseModel):
    """Persisted report metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    report_type: str
    period_start: datetime | None
    period_end: datetime | None
    format: str
    status: str
    file_path: str | None
    summary_json: dict[str, Any]
    generated_by: str | None
    created_at: datetime


class IntelligenceSummaryResponse(BaseModel):
    """Structured security intelligence correlation and trend analytics."""

    executive_summary: str
    metrics: dict[str, Any]
    recurring_patterns: list[dict[str, Any]]
    risk_trend: list[dict[str, Any]]
    investigation_summaries: list[dict[str, Any]]
    recommendations: list[str]
