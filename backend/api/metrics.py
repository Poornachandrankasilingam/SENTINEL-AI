"""Monitoring metrics API routes (/api/v1/metrics/*) and Agent 01 trigger."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.base import AgentExecutionInput, run_agent_tracked
from backend.agents.monitoring.agent import MonitoringAgent
from backend.api.ws import ws_manager
from backend.database.session import get_db_session
from backend.models.entities import User
from backend.schemas.monitoring import MonitoringOverviewMetricsResponse, MonitoringUsageResponse
from backend.security.auth import get_current_user, require_roles, verify_ipc_token
from backend.services.monitoring_service import compute_monitoring_overview, compute_usage_timeseries

router = APIRouter(prefix="/metrics", tags=["monitoring-metrics"])


@router.get("/overview", response_model=MonitoringOverviewMetricsResponse, dependencies=[Depends(verify_ipc_token)])
async def metrics_overview(
    application_id: str | None = None,
    provider: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> MonitoringOverviewMetricsResponse:
    """Return aggregated request count, latency, tokens, error rate, and application health."""
    return await compute_monitoring_overview(
        db,
        application_id=application_id,
        provider=provider,
        start_date=start_date,
        end_date=end_date,
    )


@router.get("/usage", response_model=MonitoringUsageResponse, dependencies=[Depends(verify_ipc_token)])
async def metrics_usage(
    application_id: str | None = None,
    provider: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    interval: Literal["hour", "day"] = Query(default="hour"),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> MonitoringUsageResponse:
    """Return time-series telemetry buckets for traffic, latency, errors, and token usage."""
    return await compute_usage_timeseries(
        db,
        application_id=application_id,
        provider=provider,
        start_date=start_date,
        end_date=end_date,
        interval=interval,
    )


@router.post("/evaluate", dependencies=[Depends(verify_ipc_token)])
async def run_monitoring_evaluation(
    application_id: str | None = None,
    window_minutes: int = Query(default=60, ge=5, le=10080),
    _: User = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    """Run Agent 01 (AI Monitoring Agent) on persisted events and emit any alerts."""
    run, output = await run_agent_tracked(
        db,
        MonitoringAgent(),
        AgentExecutionInput(
            application_id=application_id,
            parameters={"window_minutes": window_minutes},
        ),
    )
    await db.commit()
    await ws_manager.broadcast(
        "agent.monitoring.completed",
        {"run_id": run.id, "alerts_count": len(output.alerts), "summary": output.summary},
    )
    return {"run_id": run.id, "output": output.model_dump(mode="json")}
