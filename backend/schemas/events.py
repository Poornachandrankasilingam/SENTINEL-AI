"""Pydantic schemas for normalized monitoring event ingestion and authorized proxy calls."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

EventStatusType = Literal["success", "error", "timeout", "blocked"]


class NormalizedEventIn(BaseModel):
    """Provider-agnostic AI monitoring event schema sent by SDKs or proxy."""

    application_id: str | None = None
    integration_id: str | None = None
    trace_id: str | None = Field(default=None, max_length=64)
    span_id: str | None = Field(default=None, max_length=64)
    event_type: str = Field(default="llm_request", max_length=64)
    provider: str = Field(min_length=1, max_length=64)
    model_name: str = Field(min_length=1, max_length=128)
    status: EventStatusType = "success"
    status_code: int | None = Field(default=200, ge=100, le=599)
    latency_ms: float = Field(default=0.0, ge=0.0, le=3_600_000.0)
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    error_code: str | None = Field(default=None, max_length=64)
    error_message: str | None = Field(default=None, max_length=1000)
    prompt_text: str | None = Field(default=None, max_length=64_000)
    response_text: str | None = Field(default=None, max_length=64_000)
    metadata: dict[str, Any] = Field(default_factory=dict)
    is_demo: bool = False
    timestamp: datetime | None = None


class NormalizedEventBatchIn(BaseModel):
    """Batch ingestion request for SDK buffering."""

    events: list[NormalizedEventIn] = Field(min_length=1, max_length=100)


class MonitoringEventResponse(BaseModel):
    """Persisted monitoring event representation (safe, redacted)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    application_id: str
    model_id: str | None
    integration_id: str | None
    trace_id: str | None
    span_id: str | None
    event_type: str
    provider: str
    model_name: str
    status: str
    status_code: int | None
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost_usd: float
    error_code: str | None
    error_message: str | None
    request_hash: str | None
    sanitized_preview: str | None
    metadata_json: dict[str, Any]
    is_demo: bool
    timestamp: datetime
    created_at: datetime


class EventIngestResponse(BaseModel):
    """Result returned after ingesting one or more monitoring events."""

    ingested_count: int
    event_ids: list[str]
    application_id: str


class AuthorizedProxyRequest(BaseModel):
    """Request forwarded through an explicitly authorized SENTINEL monitoring proxy."""

    model_name: str = Field(min_length=1, max_length=128)
    messages: list[dict[str, str]] = Field(min_length=1, max_length=100)
    temperature: float | None = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=512, ge=1, le=32768)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AuthorizedProxyResponse(BaseModel):
    """Normalized proxy response plus created telemetry event ID."""

    event_id: str
    provider: str
    model_name: str
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    response_text: str
    raw_provider_status: int
