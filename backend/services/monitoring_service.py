"""Monitoring calculations, time-series aggregation, and Agent 01 telemetry evaluation."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database.base import utc_now
from backend.models.entities import Application, Integration, ModelRegistry, MonitoringEvent
from backend.schemas.monitoring import (
    ApplicationHealthSummary,
    MonitoringAlert,
    MonitoringOverviewMetricsResponse,
    MonitoringUsageResponse,
    ProviderMetricBreakdown,
    UsageBucketPoint,
)


def compute_p95(values: list[float]) -> float:
    """Calculate 95th percentile latency cleanly."""
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round(0.95 * (len(ordered) - 1)))))
    return round(float(ordered[idx]), 2)


async def fetch_filtered_events(
    db: AsyncSession,
    *,
    application_id: str | None = None,
    provider: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
) -> list[MonitoringEvent]:
    """Query monitoring events matching filters ordered chronologically."""
    stmt = select(MonitoringEvent).order_by(MonitoringEvent.timestamp.asc())
    if application_id:
        stmt = stmt.where(MonitoringEvent.application_id == application_id)
    if provider:
        stmt = stmt.where(MonitoringEvent.provider == provider)
    if start_date:
        stmt = stmt.where(MonitoringEvent.timestamp >= start_date)
    if end_date:
        stmt = stmt.where(MonitoringEvent.timestamp <= end_date)
    return list((await db.execute(stmt)).scalars().all())


async def compute_monitoring_overview(
    db: AsyncSession,
    *,
    application_id: str | None = None,
    provider: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
) -> MonitoringOverviewMetricsResponse:
    """Aggregate real-time monitoring metrics, provider breakdowns, and app health."""
    events = await fetch_filtered_events(
        db,
        application_id=application_id,
        provider=provider,
        start_date=start_date,
        end_date=end_date,
    )

    total = len(events)
    errors = sum(1 for e in events if e.status in {"error", "timeout", "blocked"})
    success = total - errors
    latencies = [float(e.latency_ms) for e in events]
    avg_latency = round(sum(latencies) / total, 2) if total else 0.0
    p95_latency = compute_p95(latencies)
    prompt_tokens = sum(int(e.prompt_tokens) for e in events)
    completion_tokens = sum(int(e.completion_tokens) for e in events)
    total_tokens = sum(int(e.total_tokens) for e in events)
    total_cost = round(sum(float(e.estimated_cost_usd) for e in events), 6)
    error_rate = round(errors / total, 4) if total else 0.0

    # Provider breakdown
    by_provider: dict[str, list[MonitoringEvent]] = defaultdict(list)
    for ev in events:
        by_provider[ev.provider].append(ev)

    provider_breakdown: list[ProviderMetricBreakdown] = []
    for prov_name, prov_events in sorted(by_provider.items()):
        p_total = len(prov_events)
        p_err = sum(1 for e in prov_events if e.status in {"error", "timeout", "blocked"})
        p_lat = round(sum(float(e.latency_ms) for e in prov_events) / p_total, 2)
        provider_breakdown.append(
            ProviderMetricBreakdown(
                provider=prov_name,
                request_count=p_total,
                error_count=p_err,
                error_rate=round(p_err / p_total, 4),
                avg_latency_ms=p_lat,
                total_tokens=sum(int(e.total_tokens) for e in prov_events),
                estimated_cost_usd=round(sum(float(e.estimated_cost_usd) for e in prov_events), 6),
            )
        )

    # Application health summaries
    apps_stmt = select(Application).order_by(Application.name.asc())
    if application_id:
        apps_stmt = apps_stmt.where(Application.id == application_id)
    apps = (await db.execute(apps_stmt)).scalars().all()

    integrations = (await db.execute(select(Integration))).scalars().all()
    models = (await db.execute(select(ModelRegistry).where(ModelRegistry.status == "active"))).scalars().all()

    events_by_app: dict[str, list[MonitoringEvent]] = defaultdict(list)
    for ev in events:
        events_by_app[ev.application_id].append(ev)

    app_health: list[ApplicationHealthSummary] = []
    for app in apps:
        app_events = events_by_app.get(app.id, [])
        a_total = len(app_events)
        a_err = sum(1 for e in app_events if e.status in {"error", "timeout", "blocked"})
        a_err_rate = round(a_err / a_total, 4) if a_total else 0.0
        a_latencies = [float(e.latency_ms) for e in app_events]
        a_avg_lat = round(sum(a_latencies) / a_total, 2) if a_total else 0.0
        a_p95_lat = compute_p95(a_latencies)

        app_ints = [i for i in integrations if i.application_id == app.id]
        healthy_ints = sum(1 for i in app_ints if i.is_enabled and i.health_status == "healthy")
        app_models = [m for m in models if m.application_id == app.id]

        health = "healthy"
        if app.status == "isolated" or (a_total >= 3 and a_err_rate >= 0.5):
            health = "critical"
        elif (a_total > 0 and a_err_rate >= 0.15) or any(
            i.is_enabled and i.health_status in {"unreachable", "error", "unauthorized"} for i in app_ints
        ):
            health = "degraded"
        elif a_total == 0 and not app_ints:
            health = "idle"

        app_health.append(
            ApplicationHealthSummary(
                application_id=app.id,
                application_name=app.name,
                environment=app.environment,
                status=app.status,
                health_status=health,
                request_count=a_total,
                error_count=a_err,
                error_rate=a_err_rate,
                avg_latency_ms=a_avg_lat,
                p95_latency_ms=a_p95_lat,
                total_tokens=sum(int(e.total_tokens) for e in app_events),
                active_models=len(app_models),
                integrations_healthy=healthy_ints,
                integrations_total=len(app_ints),
            )
        )

    return MonitoringOverviewMetricsResponse(
        total_requests=total,
        success_requests=success,
        error_requests=errors,
        error_rate=error_rate,
        avg_latency_ms=avg_latency,
        p95_latency_ms=p95_latency,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        estimated_cost_usd=total_cost,
        provider_breakdown=provider_breakdown,
        application_health=app_health,
    )


async def compute_usage_timeseries(
    db: AsyncSession,
    *,
    application_id: str | None = None,
    provider: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    interval: str = "hour",
) -> MonitoringUsageResponse:
    """Compute chronological bucketed traffic, latency, error, and token series."""
    end_dt = end_date or utc_now()
    start_dt = start_date or (end_dt - timedelta(hours=24 if interval == "hour" else 24 * 7))

    events = await fetch_filtered_events(
        db,
        application_id=application_id,
        provider=provider,
        start_date=start_dt,
        end_date=end_dt,
    )

    buckets: dict[str, list[MonitoringEvent]] = defaultdict(list)
    for ev in events:
        ts = ev.timestamp.astimezone(timezone.utc) if ev.timestamp.tzinfo else ev.timestamp.replace(tzinfo=timezone.utc)
        key = ts.strftime("%Y-%m-%d %H:00") if interval == "hour" else ts.strftime("%Y-%m-%d")
        buckets[key].append(ev)

    series: list[UsageBucketPoint] = []
    for key in sorted(buckets.keys()):
        items = buckets[key]
        cnt = len(items)
        errs = sum(1 for e in items if e.status in {"error", "timeout", "blocked"})
        avg_lat = round(sum(float(e.latency_ms) for e in items) / cnt, 2)
        toks = sum(int(e.total_tokens) for e in items)
        series.append(
            UsageBucketPoint(
                bucket=key,
                request_count=cnt,
                error_count=errs,
                avg_latency_ms=avg_lat,
                total_tokens=toks,
            )
        )

    return MonitoringUsageResponse(
        interval=interval,
        start_date=start_dt,
        end_date=end_dt,
        series=series,
    )
