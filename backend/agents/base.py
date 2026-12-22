"""Shared Pydantic contracts and execution wrapper for SENTINEL AI agents."""

from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.exceptions import AuthorizationError, NotFoundError
from backend.database.base import new_uuid, utc_now
from backend.models.entities import Agent, AgentRun


class AgentExecutionInput(BaseModel):
    """Validated input envelope passed into any SENTINEL AI agent."""

    application_id: str | None = None
    event_id: str | None = None
    threat_id: str | None = None
    incident_id: str | None = None
    orchestration_run_id: str | None = None
    trace_id: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)


class AgentExecutionOutput(BaseModel):
    """Structured result emitted by any SENTINEL AI agent."""

    agent_code: str
    status: str = "completed"
    summary: str
    findings_count: int = 0
    metrics: dict[str, Any] = Field(default_factory=dict)
    alerts: list[dict[str, Any]] = Field(default_factory=list)
    data: dict[str, Any] = Field(default_factory=dict)
    completed_at: datetime = Field(default_factory=utc_now)


class BaseSentinelAgent(ABC):
    """Least-privilege base class for SENTINEL AI's five core agents."""

    agent_code: str
    required_permissions: tuple[str, ...] = ()
    default_timeout_seconds: float = 30.0

    def verify_permissions(self, agent_record: Agent) -> None:
        """Ensure the database-configured agent retains every required least-privilege scope."""
        granted = set(agent_record.permissions_json or [])
        missing = [perm for perm in self.required_permissions if perm not in granted]
        if missing:
            raise AuthorizationError(
                f"Agent '{self.agent_code}' lacks required permissions: {', '.join(missing)}",
                details={"missing_permissions": missing},
            )

    @abstractmethod
    async def execute(
        self,
        db: AsyncSession,
        agent_record: Agent,
        payload: AgentExecutionInput,
    ) -> AgentExecutionOutput:
        """Run agent business logic using explicit validated inputs."""


async def run_agent_tracked(
    db: AsyncSession,
    agent_impl: BaseSentinelAgent,
    payload: AgentExecutionInput,
    *,
    timeout_seconds: float | None = None,
) -> tuple[AgentRun, AgentExecutionOutput]:
    """Execute an agent with permission checks, timeout guard, and persisted AgentRun tracing."""
    agent_record = (await db.execute(select(Agent).where(Agent.code == agent_impl.agent_code))).scalar_one_or_none()
    if agent_record is None:
        raise NotFoundError(f"Agent '{agent_impl.agent_code}' is not registered.")
    if not agent_record.is_enabled:
        raise AuthorizationError(f"Agent '{agent_impl.agent_code}' is currently disabled.")

    agent_impl.verify_permissions(agent_record)

    run = AgentRun(
        id=new_uuid(),
        agent_id=agent_record.id,
        orchestration_run_id=payload.orchestration_run_id,
        trigger_event_id=payload.event_id,
        status="running",
        started_at=utc_now(),
        input_summary_json=payload.model_dump(exclude_none=True),
        output_summary_json={},
        trace_id=payload.trace_id or new_uuid(),
    )
    agent_record.status = "running"
    agent_record.total_runs += 1
    agent_record.last_run_at = run.started_at
    db.add(run)
    await db.flush()

    start_perf = time.perf_counter()
    effective_timeout = timeout_seconds or float(
        (agent_record.config_json or {}).get("timeout_seconds", agent_impl.default_timeout_seconds)
    )

    try:
        output = await asyncio.wait_for(
            agent_impl.execute(db, agent_record, payload),
            timeout=effective_timeout,
        )
        duration_ms = round((time.perf_counter() - start_perf) * 1000.0, 2)
        run.status = "completed"
        run.completed_at = utc_now()
        run.duration_ms = duration_ms
        run.output_summary_json = output.model_dump(mode="json")
        agent_record.status = "idle"
        agent_record.success_count += 1
        agent_record.last_error = None
        await db.flush()
        return run, output
    except Exception as exc:
        duration_ms = round((time.perf_counter() - start_perf) * 1000.0, 2)
        run.status = "failed"
        run.completed_at = utc_now()
        run.duration_ms = duration_ms
        run.error_message = str(exc)
        agent_record.status = "error"
        agent_record.failure_count += 1
        agent_record.last_error = str(exc)
        await db.flush()
        raise
