"""System health, diagnostics, backup/restore, and overview dashboard schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Lightweight sidecar readiness response."""

    status: str
    service: str
    version: str
    timestamp: datetime


class SystemStatusResponse(BaseModel):
    """Authenticated system diagnostic status."""

    status: str
    version: str
    environment: str
    database_connected: bool
    database_dialect: str
    encryption_ready: bool
    registered_agents: int
    enabled_agents: int
    uptime_seconds: float
    demo_mode: bool
    store_raw_prompts: bool
    data_dir: str


class BackupRequest(BaseModel):
    """Trigger database backup."""

    label: str | None = Field(default="manual", max_length=32)


class BackupManifestResponse(BaseModel):
    """Metadata of a stored SQLite backup."""

    filename: str
    size_bytes: int
    sha256: str
    created_at: str
    label: str


class RestoreRequest(BaseModel):
    """Request restoration from a recorded backup filename."""

    filename: str = Field(min_length=5, max_length=160)


class DashboardOverviewResponse(BaseModel):
    """Real-time aggregated overview metrics sourced strictly from persisted records."""

    total_applications: int
    active_models: int
    total_monitored_requests: int
    detected_threats: int
    critical_incidents: int
    open_vulnerabilities: int
    pending_approvals: int
    average_latency_ms: float
    agent_status_summary: list[dict[str, Any]]
    severity_distribution: dict[str, int]
    recent_events: list[dict[str, Any]]
    recent_incidents: list[dict[str, Any]]
    demo_mode: bool
