"""Agent 03 — AI Security Auditor for authorized posture, auth, guardrail, and dependency audits."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.base import AgentExecutionInput, AgentExecutionOutput, BaseSentinelAgent
from backend.agents.security_auditor.adapters import (
    inspect_llm_redteam_adapters,
    run_bandit_adapter,
    run_pip_audit_adapter,
)
from backend.core.exceptions import AuthorizationError, NotFoundError
from backend.database.base import new_uuid, utc_now
from backend.models.entities import (
    Agent,
    Application,
    AuditRun,
    Integration,
    SecurityPolicy,
    Threat,
    Vulnerability,
)


class SecurityAuditorAgent(BaseSentinelAgent):
    """Audits explicitly authorized AI applications for configuration, auth, and guardrail risks."""

    agent_code = "agent_03_security_auditor"
    required_permissions = ("read:applications", "read:integrations", "read:policies", "write:vulnerabilities")

    async def execute(
        self,
        db: AsyncSession,
        agent_record: Agent,
        payload: AgentExecutionInput,
    ) -> AgentExecutionOutput:
        app_id = payload.application_id
        if not app_id:
            raise ValueError("application_id is required for SecurityAuditorAgent.")

        app = (await db.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()
        if app is None:
            raise NotFoundError(f"Application '{app_id}' does not exist.")

        if not app.is_authorized_for_audit:
            raise AuthorizationError(
                f"Application '{app.name}' is not explicitly authorized for security auditing.",
                details={"application_id": app.id},
            )

        scan_profile = str(payload.parameters.get("scan_profile", "standard"))
        initiated_by = payload.parameters.get("initiated_by")

        audit_run = AuditRun(
            id=new_uuid(),
            application_id=app.id,
            initiated_by=initiated_by,
            scan_profile=scan_profile,
            status="running",
            findings_count=0,
            summary_json={},
            started_at=utc_now(),
        )
        db.add(audit_run)
        await db.flush()

        integrations = list(
            (await db.execute(select(Integration).where(Integration.application_id == app.id))).scalars().all()
        )
        policies = list((await db.execute(select(SecurityPolicy).where(SecurityPolicy.is_enabled.is_(True)))).scalars().all())
        unresolved_threats = list(
            (
                await db.execute(
                    select(Threat).where(Threat.application_id == app.id, Threat.status.in_(["detected", "investigating"]))
                )
            )
            .scalars()
            .all()
        )

        findings_specs: list[dict[str, Any]] = []

        # 1. Privacy & Data Exposure checks
        if app.store_raw_prompts:
            findings_specs.append(
                {
                    "scanner_source": "sentinel_auditor",
                    "rule_id": "AUD-PRIV-001",
                    "title": "Raw prompt and response capture is enabled on application",
                    "category": "data_exposure",
                    "severity": "medium",
                    "description": (
                        f"Application '{app.name}' has store_raw_prompts=True, increasing exposure risk if prompts contain PII or secrets."
                    ),
                    "remediation": "Disable store_raw_prompts unless required for short-lived encrypted incident investigation.",
                    "evidence_json": {"store_raw_prompts": True, "environment": app.environment},
                }
            )

        # 2. Integration & Authentication checks
        if not integrations:
            findings_specs.append(
                {
                    "scanner_source": "sentinel_auditor",
                    "rule_id": "AUD-MON-002",
                    "title": "Registered AI application has no active monitoring integration",
                    "category": "visibility_gap",
                    "severity": "medium" if app.risk_tier in {"high", "critical"} else "low",
                    "description": f"Application '{app.name}' has zero configured SDK or proxy integrations.",
                    "remediation": "Connect a Python/JS SDK or authorized proxy integration in Integrations.",
                    "evidence_json": {"integrations_count": 0, "risk_tier": app.risk_tier},
                }
            )

        for integ in integrations:
            is_cloud = integ.provider in {"openai", "gemini", "anthropic", "azure_ai"}
            if is_cloud and not integ.encrypted_credentials:
                findings_specs.append(
                    {
                        "scanner_source": "sentinel_auditor",
                        "rule_id": "AUD-AUTH-003",
                        "title": f"Cloud integration '{integ.provider}' missing encrypted API credentials",
                        "category": "authentication",
                        "severity": "high",
                        "description": (
                            f"Cloud connector '{integ.provider}' lacks stored encrypted credentials for authenticated health verification."
                        ),
                        "remediation": "Configure API credentials via Integration Manager so they are encrypted in the OS-backed vault.",
                        "evidence_json": {"integration_id": integ.id, "provider": integ.provider},
                    }
                )

            if integ.endpoint_url:
                parsed = urlparse(integ.endpoint_url)
                host = (parsed.hostname or "").lower()
                if parsed.scheme == "http" and host not in {"127.0.0.1", "localhost", "::1"}:
                    findings_specs.append(
                        {
                            "scanner_source": "sentinel_auditor",
                            "rule_id": "AUD-TRANS-004",
                            "title": f"Unencrypted HTTP endpoint configured for remote provider '{integ.provider}'",
                            "category": "transport_security",
                            "severity": "critical",
                            "description": f"Endpoint '{integ.endpoint_url}' uses plaintext HTTP over a non-loopback interface.",
                            "remediation": "Switch the integration endpoint to HTTPS/TLS immediately.",
                            "evidence_json": {"integration_id": integ.id, "endpoint_url": integ.endpoint_url},
                        }
                    )

            cfg = integ.config_json or {}
            if integ.integration_method == "proxy" and not cfg.get("proxy_authorized", False):
                findings_specs.append(
                    {
                        "scanner_source": "sentinel_auditor",
                        "rule_id": "AUD-PERM-005",
                        "title": f"Proxy integration '{integ.provider}' lacks explicit proxy authorization flag",
                        "category": "access_control",
                        "severity": "medium",
                        "description": "Proxy mode was selected without explicit proxy_authorized opt-in.",
                        "remediation": "Review and explicitly authorize proxy routing or switch to SDK instrumentation.",
                        "evidence_json": {"integration_id": integ.id, "proxy_authorized": False},
                    }
                )

            if integ.is_enabled and integ.health_status in {"unauthorized", "error", "unreachable"}:
                findings_specs.append(
                    {
                        "scanner_source": "sentinel_auditor",
                        "rule_id": "AUD-AVAIL-006",
                        "title": f"Enabled connector '{integ.provider}' failed last connectivity check ({integ.health_status})",
                        "category": "availability_and_auth",
                        "severity": "medium",
                        "description": integ.last_error or "Provider health probe reported non-healthy state.",
                        "remediation": "Verify API token permissions, endpoint URL, and local server availability.",
                        "evidence_json": {"integration_id": integ.id, "health_status": integ.health_status},
                    }
                )

        # 3. Guardrail & Governance Policy checks
        global_policy = next((p for p in policies if p.policy_type == "global"), None)
        if global_policy is None or not (global_policy.config_json or {}).get("require_human_approval_for_response", True):
            findings_specs.append(
                {
                    "scanner_source": "sentinel_auditor",
                    "rule_id": "AUD-HITL-007",
                    "title": "Human-in-the-Loop approval enforcement is disabled or missing",
                    "category": "policy_governance",
                    "severity": "critical",
                    "description": "Global security policy does not enforce administrator approval before critical response execution.",
                    "remediation": "Enable require_human_approval_for_response in Security Policies immediately.",
                    "evidence_json": {"policy_present": global_policy is not None},
                }
            )

        if any(t.severity in {"high", "critical"} for t in unresolved_threats):
            findings_specs.append(
                {
                    "scanner_source": "sentinel_auditor",
                    "rule_id": "AUD-GUARD-008",
                    "title": "Unresolved high/critical threats require guardrail review",
                    "category": "guardrails",
                    "severity": "high",
                    "description": (
                        f"Application '{app.name}' has {len(unresolved_threats)} open or investigating threats without completed remediation."
                    ),
                    "remediation": "Triage detected threats in Threat Center, create containment proposals, and harden input/output guardrails.",
                    "evidence_json": {"unresolved_threat_count": len(unresolved_threats)},
                }
            )

        # 4. Optional sandboxed local tooling adapters (Bandit / pip-audit / Garak / PyRIT status)
        adapter_statuses: dict[str, Any] = inspect_llm_redteam_adapters()
        if scan_profile in {"deep", "dependency"}:
            project_root = Path(__file__).resolve().parents[3]
            pip_res = await run_pip_audit_adapter(project_root)
            adapter_statuses["pip_audit"] = {k: v for k, v in pip_res.items() if k != "findings"}
            for f in pip_res.get("findings", []):
                findings_specs.append(
                    {
                        "scanner_source": "pip_audit",
                        "rule_id": f["rule_id"],
                        "title": f["title"],
                        "category": "dependency_vulnerability",
                        "severity": f["severity"],
                        "description": f["description"],
                        "remediation": f"Upgrade dependency to fixed version(s): {f.get('fix_versions')}",
                        "evidence_json": f,
                    }
                )
            if scan_profile == "deep":
                bandit_res = await run_bandit_adapter(project_root / "backend")
                adapter_statuses["bandit"] = {k: v for k, v in bandit_res.items() if k != "findings"}
                for f in bandit_res.get("findings", []):
                    findings_specs.append(
                        {
                            "scanner_source": "bandit",
                            "rule_id": f["rule_id"],
                            "title": f["title"],
                            "category": "static_code_security",
                            "severity": f["severity"],
                            "description": f["description"],
                            "remediation": "Review flagged Python source line and remediate insecure pattern.",
                            "evidence_json": f,
                        }
                    )

        persisted: list[Vulnerability] = []
        for spec in findings_specs:
            vuln = Vulnerability(
                application_id=app.id,
                audit_run_id=audit_run.id,
                scanner_source=spec["scanner_source"],
                rule_id=spec["rule_id"],
                title=spec["title"],
                category=spec["category"],
                severity=spec["severity"],
                description=spec["description"],
                remediation=spec["remediation"],
                status="open",
                evidence_json=spec["evidence_json"],
            )
            db.add(vuln)
            persisted.append(vuln)

        audit_run.status = "completed"
        audit_run.completed_at = utc_now()
        audit_run.findings_count = len(persisted)
        audit_run.summary_json = {
            "scan_profile": scan_profile,
            "findings_count": len(persisted),
            "severity_counts": {
                sev: sum(1 for v in persisted if v.severity == sev)
                for sev in ("low", "medium", "high", "critical")
            },
            "adapter_statuses": adapter_statuses,
        }
        await db.flush()

        return AgentExecutionOutput(
            agent_code=self.agent_code,
            status="completed",
            summary=f"Completed '{scan_profile}' security audit for '{app.name}' with {len(persisted)} findings.",
            findings_count=len(persisted),
            metrics={"findings_count": len(persisted)},
            data={
                "audit_run_id": audit_run.id,
                "vulnerability_ids": [v.id for v in persisted],
                "adapter_statuses": adapter_statuses,
            },
        )
