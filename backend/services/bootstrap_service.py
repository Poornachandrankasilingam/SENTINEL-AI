"""Initial system registry seeding (agents and default security policy)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import get_settings
from backend.models.entities import Agent, SecurityPolicy

CORE_AGENTS = [
    {
        "code": "agent_01_monitoring",
        "name": "AI Monitoring Agent",
        "description": "Monitors AI application requests, latency, tokens, errors, availability, and traffic anomalies.",
        "permissions_json": ["read:applications", "read:events", "write:alerts", "read:integrations"],
        "config_json": {"latency_threshold_ms": 4000, "error_rate_threshold": 0.10, "poll_interval_seconds": 30},
    },
    {
        "code": "agent_02_threat_detection",
        "name": "AI Threat Detection Agent",
        "description": "Detects prompt injection, jailbreaks, secret/PII exposure, and abnormal agent behavior using rules and AI.",
        "permissions_json": ["read:events", "write:threats", "read:policies"],
        "config_json": {"hybrid_ai_enabled": False, "min_confidence": 0.55},
    },
    {
        "code": "agent_03_security_auditor",
        "name": "AI Security Auditor",
        "description": "Audits authorized AI application configurations, authentication, permissions, and guardrails.",
        "permissions_json": ["read:applications", "read:integrations", "read:policies", "write:vulnerabilities"],
        "config_json": {"authorized_only": True, "include_dependency_audit": True},
    },
    {
        "code": "agent_04_response",
        "name": "Autonomous Response Agent",
        "description": "Investigates correlated incidents and proposes containment actions gated by strict Human-in-the-Loop approval.",
        "permissions_json": ["read:incidents", "read:threats", "write:approvals", "execute:approved_actions"],
        "config_json": {"require_human_approval": True, "approval_ttl_minutes": 30},
    },
    {
        "code": "agent_05_intelligence",
        "name": "AI Security Intelligence & Reporting Agent",
        "description": "Correlates recurring patterns across incidents and generates executive analytics, PDF, and CSV reports.",
        "permissions_json": ["read:incidents", "read:threats", "read:vulnerabilities", "write:reports"],
        "config_json": {"default_report_format": "pdf", "trend_window_days": 30},
    },
]


async def ensure_system_defaults(db: AsyncSession) -> None:
    """Idempotently register the 5 core agents and default global security policy."""
    existing_codes = set((await db.execute(select(Agent.code))).scalars().all())
    for spec in CORE_AGENTS:
        if spec["code"] not in existing_codes:
            db.add(
                Agent(
                    code=spec["code"],
                    name=spec["name"],
                    description=spec["description"],
                    is_enabled=True,
                    status="idle",
                    config_json=spec["config_json"],
                    permissions_json=spec["permissions_json"],
                )
            )

    policy_exists = (
        await db.execute(select(SecurityPolicy.id).where(SecurityPolicy.name == "Default Enterprise Security Policy"))
    ).scalar_one_or_none()
    if policy_exists is None:
        settings = get_settings()
        db.add(
            SecurityPolicy(
                name="Default Enterprise Security Policy",
                description="Baseline risk scoring thresholds, prompt privacy defaults, and HITL response enforcement.",
                policy_type="global",
                is_enabled=True,
                retention_days=settings.default_retention_days,
                config_json={
                    "store_raw_prompts": settings.store_raw_prompts,
                    "require_human_approval_for_response": True,
                    "approval_ttl_minutes": settings.approval_ttl_minutes,
                    "allowed_response_actions": ["block_pattern", "rate_limit", "isolate_integration"],
                },
                risk_thresholds_json={
                    "low": [0, 24],
                    "medium": [25, 49],
                    "high": [50, 74],
                    "critical": [75, 100],
                    "weights": {"severity": 0.35, "impact": 0.25, "confidence": 0.20, "exposure": 0.20},
                },
            )
        )

    await db.commit()
