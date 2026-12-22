"""Agent 05 — AI Security Intelligence & Reporting Agent (full implementation in Phase 8)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.base import AgentExecutionInput, AgentExecutionOutput, BaseSentinelAgent
from backend.models.entities import Agent


class SecurityIntelligenceAgent(BaseSentinelAgent):
    """Correlates incidents, identifies recurring patterns, and generates security intelligence."""

    agent_code = "agent_05_intelligence"
    required_permissions = ("read:incidents", "read:threats", "read:vulnerabilities", "write:reports")

    async def execute(
        self,
        db: AsyncSession,
        agent_record: Agent,
        payload: AgentExecutionInput,
    ) -> AgentExecutionOutput:
        from backend.services.intelligence_service import build_security_intelligence_summary

        summary = await build_security_intelligence_summary(db)
        return AgentExecutionOutput(
            agent_code=self.agent_code,
            status="completed",
            summary=summary["executive_summary"],
            findings_count=len(summary["recurring_patterns"]),
            metrics=summary["metrics"],
            data=summary,
        )
