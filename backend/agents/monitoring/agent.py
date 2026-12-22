"""Agent 01 — AI Monitoring Agent."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.base import AgentExecutionInput, AgentExecutionOutput, BaseSentinelAgent
from backend.database.base import utc_now
from backend.models.entities import Agent, Integration, MonitoringEvent
from backend.services.monitoring_service import compute_monitoring_overview, fetch_filtered_events


class MonitoringAgent(BaseSentinelAgent):
    """Analyzes telemetry latency, error rates, availability, token bursts, and traffic spikes."""

    agent_code = "agent_01_monitoring"
    required_permissions = ("read:applications", "read:events", "write:alerts", "read:integrations")

    async def execute(
        self,
        db: AsyncSession,
        agent_record: Agent,
        payload: AgentExecutionInput,
    ) -> AgentExecutionOutput:
        cfg = agent_record.config_json or {}
        latency_threshold = float(cfg.get("latency_threshold_ms", 4000.0))
        error_rate_threshold = float(cfg.get("error_rate_threshold", 0.10))
        burst_threshold = int(cfg.get("traffic_burst_threshold", 50))
        token_spike_threshold = int(cfg.get("token_spike_threshold", 15000))

        now = utc_now()
        window_start = now - timedelta(minutes=int(payload.parameters.get("window_minutes", 60)))

        overview = await compute_monitoring_overview(
            db,
            application_id=payload.application_id,
            start_date=window_start,
            end_date=now,
        )
        recent_events = await fetch_filtered_events(
            db,
            application_id=payload.application_id,
            start_date=window_start,
            end_date=now,
        )

        alerts: list[dict[str, object]] = []

        for app_health in overview.application_health:
            if app_health.request_count > 0 and app_health.avg_latency_ms > latency_threshold:
                alerts.append(
                    {
                        "alert_type": "high_latency",
                        "severity": "medium",
                        "application_id": app_health.application_id,
                        "application_name": app_health.application_name,
                        "title": f"High average AI API latency on {app_health.application_name}",
                        "message": (
                            f"Average latency {app_health.avg_latency_ms} ms exceeded threshold "
                            f"{latency_threshold} ms across {app_health.request_count} requests."
                        ),
                        "metric_value": app_health.avg_latency_ms,
                        "threshold_value": latency_threshold,
                    }
                )

            if app_health.request_count >= 3 and app_health.error_rate > error_rate_threshold:
                alerts.append(
                    {
                        "alert_type": "elevated_error_rate",
                        "severity": "high" if app_health.error_rate >= 0.4 else "medium",
                        "application_id": app_health.application_id,
                        "application_name": app_health.application_name,
                        "title": f"Elevated API failure rate on {app_health.application_name}",
                        "message": (
                            f"Error rate {round(app_health.error_rate * 100, 1)}% "
                            f"({app_health.error_count}/{app_health.request_count}) exceeded "
                            f"{round(error_rate_threshold * 100, 1)}%."
                        ),
                        "metric_value": app_health.error_rate,
                        "threshold_value": error_rate_threshold,
                    }
                )

            if app_health.request_count >= burst_threshold:
                alerts.append(
                    {
                        "alert_type": "traffic_spike",
                        "severity": "medium",
                        "application_id": app_health.application_id,
                        "application_name": app_health.application_name,
                        "title": f"Unusual traffic volume spike on {app_health.application_name}",
                        "message": f"{app_health.request_count} requests observed in the monitoring window.",
                        "metric_value": float(app_health.request_count),
                        "threshold_value": float(burst_threshold),
                    }
                )

        # Check individual token spike anomalies
        for ev in recent_events:
            if ev.total_tokens >= token_spike_threshold:
                alerts.append(
                    {
                        "alert_type": "token_consumption_spike",
                        "severity": "low",
                        "application_id": ev.application_id,
                        "application_name": ev.provider,
                        "title": f"High single-request token consumption ({ev.total_tokens} tokens)",
                        "message": f"Model '{ev.model_name}' consumed {ev.total_tokens} tokens on event {ev.id}.",
                        "metric_value": float(ev.total_tokens),
                        "threshold_value": float(token_spike_threshold),
                    }
                )

        # Check unhealthy enabled integrations
        int_stmt = select(Integration).where(Integration.is_enabled.is_(True))
        if payload.application_id:
            int_stmt = int_stmt.where(Integration.application_id == payload.application_id)
        for integ in (await db.execute(int_stmt)).scalars().all():
            if integ.health_status in {"unreachable", "error", "unauthorized"}:
                alerts.append(
                    {
                        "alert_type": "provider_availability",
                        "severity": "high",
                        "application_id": integ.application_id,
                        "application_name": integ.provider,
                        "title": f"Connector '{integ.provider}' health is {integ.health_status}",
                        "message": integ.last_error or f"Integration {integ.id} reported {integ.health_status}.",
                        "metric_value": 0.0,
                        "threshold_value": 1.0,
                    }
                )

        return AgentExecutionOutput(
            agent_code=self.agent_code,
            status="completed",
            summary=(
                f"Evaluated {overview.total_requests} events across "
                f"{len(overview.application_health)} applications; generated {len(alerts)} monitoring alerts."
            ),
            findings_count=len(alerts),
            metrics={
                "total_requests": overview.total_requests,
                "error_rate": overview.error_rate,
                "avg_latency_ms": overview.avg_latency_ms,
                "p95_latency_ms": overview.p95_latency_ms,
                "total_tokens": overview.total_tokens,
            },
            alerts=alerts,
            data={"application_health": [h.model_dump() for h in overview.application_health]},
        )
