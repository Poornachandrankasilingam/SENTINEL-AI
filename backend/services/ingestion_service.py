"""Normalized telemetry event ingestion service with privacy-safe prompt handling."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.ws import ws_manager
from backend.core.config import get_settings
from backend.core.exceptions import NotFoundError
from backend.core.logging import redact_secrets
from backend.database.base import utc_now
from backend.models.entities import Application, Integration, ModelRegistry, MonitoringEvent
from backend.schemas.events import NormalizedEventIn
from backend.security.crypto import CredentialVault

_PII_PATTERNS = [
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b(?:\d{3}-\d{2}-\d{4})\b"), "[REDACTED_SSN]"),
]


def sanitize_preview(text: str | None, max_len: int = 240) -> str | None:
    """Redact credentials and PII before generating a short preview."""
    if not text:
        return None
    cleaned = redact_secrets(text)
    for pattern, repl in _PII_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    cleaned = " ".join(cleaned.split())
    if len(cleaned) > max_len:
        return cleaned[: max_len - 3] + "..."
    return cleaned


def compute_request_hash(provider: str, model_name: str, prompt_text: str | None) -> str | None:
    """Create a deterministic SHA-256 hash of prompt material without storing plaintext."""
    if not prompt_text:
        return None
    material = f"{provider}:{model_name}:{prompt_text}".encode("utf-8")
    return hashlib.sha256(material).hexdigest()


async def _ensure_model_registered(
    db: AsyncSession,
    *,
    application_id: str,
    integration_id: str | None,
    provider: str,
    model_name: str,
) -> ModelRegistry:
    existing = (
        await db.execute(
            select(ModelRegistry).where(
                ModelRegistry.application_id == application_id,
                ModelRegistry.provider == provider,
                ModelRegistry.model_name == model_name,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    deployment_type = "local" if provider in {"ollama", "lm_studio", "huggingface", "vllm"} else "cloud"
    model = ModelRegistry(
        application_id=application_id,
        integration_id=integration_id,
        provider=provider,
        model_name=model_name,
        deployment_type=deployment_type,
        status="active",
        config_json={},
    )
    db.add(model)
    await db.flush()
    return model


async def ingest_monitoring_event(
    db: AsyncSession,
    event_in: NormalizedEventIn,
    *,
    resolved_application_id: str | None = None,
    resolved_integration_id: str | None = None,
) -> MonitoringEvent:
    """Persist a normalized monitoring event, updating model registry and notifying dashboard."""
    settings = get_settings()
    app_id = resolved_application_id or event_in.application_id
    if not app_id:
        raise NotFoundError("Target application_id could not be resolved for monitoring event.")

    app = (await db.execute(select(Application).where(Application.id == app_id))).scalar_one_or_none()
    if app is None:
        raise NotFoundError(f"Application '{app_id}' does not exist.")

    integration_id = resolved_integration_id or event_in.integration_id
    if integration_id:
        integration = (
            await db.execute(
                select(Integration).where(Integration.id == integration_id, Integration.application_id == app.id)
            )
        ).scalar_one_or_none()
        if integration is None:
            integration_id = None

    model = await _ensure_model_registered(
        db,
        application_id=app.id,
        integration_id=integration_id,
        provider=event_in.provider,
        model_name=event_in.model_name,
    )

    total_tokens = (
        event_in.total_tokens
        if event_in.total_tokens is not None
        else (event_in.prompt_tokens + event_in.completion_tokens)
    )

    # Encrypt raw prompts only if BOTH global settings and per-app opt-in permit raw prompt capture
    encrypted_payload: str | None = None
    if (settings.store_raw_prompts or app.store_raw_prompts) and (event_in.prompt_text or event_in.response_text):
        vault = CredentialVault(settings)
        encrypted_payload = vault.encrypt_json(
            {
                "prompt_text": event_in.prompt_text,
                "response_text": event_in.response_text,
            }
        )

    preview = sanitize_preview(event_in.prompt_text)
    req_hash = compute_request_hash(event_in.provider, event_in.model_name, event_in.prompt_text)

    row = MonitoringEvent(
        application_id=app.id,
        model_id=model.id,
        integration_id=integration_id,
        trace_id=event_in.trace_id,
        span_id=event_in.span_id,
        event_type=event_in.event_type,
        provider=event_in.provider,
        model_name=event_in.model_name,
        status=event_in.status,
        status_code=event_in.status_code,
        latency_ms=event_in.latency_ms,
        prompt_tokens=event_in.prompt_tokens,
        completion_tokens=event_in.completion_tokens,
        total_tokens=total_tokens,
        estimated_cost_usd=event_in.estimated_cost_usd,
        error_code=event_in.error_code,
        error_message=sanitize_preview(event_in.error_message, max_len=400),
        request_hash=req_hash,
        sanitized_preview=preview,
        encrypted_payload=encrypted_payload,
        metadata_json=dict(event_in.metadata),
        is_demo=event_in.is_demo or settings.demo_mode,
        timestamp=event_in.timestamp or utc_now(),
    )
    db.add(row)
    await db.flush()
    return row


async def broadcast_ingested_events(events: list[MonitoringEvent]) -> None:
    """Broadcast ingested monitoring event summaries to connected dashboard clients."""
    for ev in events:
        await ws_manager.broadcast(
            "event.ingested",
            {
                "id": ev.id,
                "application_id": ev.application_id,
                "provider": ev.provider,
                "model_name": ev.model_name,
                "status": ev.status,
                "latency_ms": ev.latency_ms,
                "total_tokens": ev.total_tokens,
                "timestamp": ev.timestamp.isoformat(),
            },
        )
