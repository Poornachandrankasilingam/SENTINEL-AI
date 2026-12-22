"""Security intelligence correlation, recurring pattern clustering, and risk trend analytics."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database.base import utc_now
from backend.models.entities import Agent, Application, Incident, MonitoringEvent, Threat, Vulnerability


async def build_security_intelligence_summary(
    db: AsyncSession,
    *,
    period_days: int = 30,
) -> dict[str, Any]:
    """Correlate threats, incidents, vulnerabilities, and monitoring trends across the platform."""
    end_dt = utc_now()
    start_dt = end_dt - timedelta(days=period_days)

    apps = {a.id: a for a in (await db.execute(select(Application))).scalars().all()}
    threats = list(
        (
            await db.execute(
                select(Threat).where(Threat.detected_at >= start_dt).order_by(Threat.detected_at.desc())
            )
        )
        .scalars()
        .all()
    )
    incidents = list(
        (
            await db.execute(
                select(Incident).where(Incident.created_at >= start_dt).order_by(Incident.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    vulnerabilities = list((await db.execute(select(Vulnerability))).scalars().all())
    events = list(
        (await db.execute(select(MonitoringEvent).where(MonitoringEvent.timestamp >= start_dt))).scalars().all()
    )
    agents = list((await db.execute(select(Agent))).scalars().all())

    # 1. Identify recurring threat patterns
    pattern_groups: dict[tuple[str, str], list[Threat]] = defaultdict(list)
    for t in threats:
        rule_id = str((t.evidence_json or {}).get("rule_id", t.threat_type))
        pattern_groups[(t.threat_type, rule_id)].append(t)

    recurring_patterns: list[dict[str, Any]] = []
    for (t_type, rule_id), items in sorted(pattern_groups.items(), key=lambda kv: len(kv[1]), reverse=True):
        affected_apps = sorted({apps[i.application_id].name if i.application_id in apps else i.application_id for i in items})
        avg_risk = round(sum(float(i.risk_score) for i in items) / len(items), 2)
        recurring_patterns.append(
            {
                "threat_type": t_type,
                "rule_id": rule_id,
                "occurrences": len(items),
                "avg_risk_score": avg_risk,
                "max_risk_score": max(float(i.risk_score) for i in items),
                "affected_applications": affected_apps,
            }
        )

    # 2. Risk trend analytics bucketed by UTC date
    daily_buckets: dict[str, list[Threat]] = defaultdict(list)
    for t in threats:
        ts = t.detected_at.astimezone(timezone.utc) if t.detected_at.tzinfo else t.detected_at.replace(tzinfo=timezone.utc)
        daily_buckets[ts.strftime("%Y-%m-%d")].append(t)

    risk_trend: list[dict[str, Any]] = []
    for day in sorted(daily_buckets.keys()):
        day_items = daily_buckets[day]
        risk_trend.append(
            {
                "date": day,
                "threat_count": len(day_items),
                "avg_risk_score": round(sum(float(i.risk_score) for i in day_items) / len(day_items), 2),
                "max_risk_score": max(float(i.risk_score) for i in day_items),
            }
        )

    # 3. Investigation summaries
    investigation_summaries = [
        {
            "incident_code": inc.incident_code,
            "title": inc.title,
            "application": apps[inc.application_id].name if inc.application_id in apps else inc.application_id,
            "severity": inc.severity,
            "risk_score": inc.risk_score,
            "status": inc.status,
            "recommended_action": inc.recommended_action,
            "steps_count": len(inc.investigation_history_json or []),
        }
        for inc in incidents[:15]
    ]

    # 4. Prioritized recommendations
    recommendations: list[str] = []
    open_vulns = [v for v in vulnerabilities if v.status in {"open", "acknowledged", "in_progress"}]
    sev_counts = Counter(t.severity for t in threats)

    if sev_counts.get("critical", 0) > 0:
        recommendations.append(
            f"Prioritize containment of {sev_counts['critical']} critical threat detections via the Human Approval Center."
        )
    if any(p["threat_type"] == "prompt_injection" and p["occurrences"] >= 2 for p in recurring_patterns):
        recommendations.append(
            "Recurring prompt injection patterns detected: deploy strict system/user prompt isolation and input pattern blocking."
        )
    if any(p["threat_type"] == "sensitive_data_exposure" for p in recurring_patterns):
        recommendations.append(
            "Credential/PII exposure signals detected: rotate exposed API keys and verify client-side SDK redaction is enabled."
        )
    if open_vulns:
        recommendations.append(
            f"Remediate {len(open_vulns)} open security audit vulnerability findings across registered applications."
        )
    if not recommendations:
        recommendations.append(
            "Security posture is stable across monitored applications; maintain periodic authorized audits and backup verification."
        )

    avg_risk = round(sum(float(t.risk_score) for t in threats) / len(threats), 2) if threats else 0.0
    executive_summary = (
        f"Across {len(apps)} registered applications over the past {period_days} days, SENTINEL AI monitored "
        f"{len(events)} requests, detected {len(threats)} threats (avg risk {avg_risk}), correlated {len(incidents)} "
        f"incidents, and tracked {len(open_vulns)} open vulnerabilities."
    )

    return {
        "executive_summary": executive_summary,
        "metrics": {
            "period_days": period_days,
            "applications_count": len(apps),
            "monitored_events": len(events),
            "threats_count": len(threats),
            "incidents_count": len(incidents),
            "open_vulnerabilities": len(open_vulns),
            "avg_risk_score": avg_risk,
            "active_agents": sum(1 for a in agents if a.is_enabled),
        },
        "recurring_patterns": recurring_patterns,
        "risk_trend": risk_trend,
        "investigation_summaries": investigation_summaries,
        "recommendations": recommendations,
    }
