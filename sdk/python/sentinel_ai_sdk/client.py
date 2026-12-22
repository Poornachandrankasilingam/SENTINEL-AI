"""Sync and async Python SDK client for SENTINEL AI event ingestion."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

import httpx


@dataclass(slots=True)
class SentinelEvent:
    """Normalized AI monitoring event sent to SENTINEL AI."""

    provider: str
    model_name: str
    status: str = "success"
    status_code: int | None = 200
    latency_ms: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int | None = None
    estimated_cost_usd: float = 0.0
    error_code: str | None = None
    error_message: str | None = None
    prompt_text: str | None = None
    response_text: str | None = None
    trace_id: str | None = None
    span_id: str | None = None
    event_type: str = "llm_request"
    metadata: dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_payload(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}


class SentinelClient:
    """Client for reporting AI telemetry from Python AI apps into SENTINEL AI."""

    def __init__(
        self,
        *,
        app_key: str,
        endpoint: str = "http://127.0.0.1:8765",
        timeout: float = 5.0,
        redact_prompts: bool = True,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.app_key = app_key
        self.endpoint = endpoint.rstrip("/")
        self.timeout = timeout
        self.redact_prompts = redact_prompts
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "X-Sentinel-App-Key": self.app_key,
        }

    def _prepare_event(self, event: SentinelEvent) -> dict[str, Any]:
        payload = event.to_payload()
        if self.redact_prompts:
            payload.pop("prompt_text", None)
            payload.pop("response_text", None)
        return payload

    def track_event(self, event: SentinelEvent) -> dict[str, Any]:
        """Synchronously send one normalized event to SENTINEL AI."""
        with httpx.Client(timeout=self.timeout, transport=self._transport) as client:
            resp = client.post(
                f"{self.endpoint}/api/v1/events/ingest",
                headers=self._headers(),
                json=self._prepare_event(event),
            )
            resp.raise_for_status()
            return resp.json()

    def track_batch(self, events: list[SentinelEvent]) -> dict[str, Any]:
        """Synchronously send up to 100 events in one batch."""
        with httpx.Client(timeout=self.timeout, transport=self._transport) as client:
            resp = client.post(
                f"{self.endpoint}/api/v1/events/ingest/batch",
                headers=self._headers(),
                json={"events": [self._prepare_event(e) for e in events]},
            )
            resp.raise_for_status()
            return resp.json()

    def trace_call(
        self,
        *,
        provider: str,
        model_name: str,
        fn: Callable[[], Any],
        prompt_text: str | None = None,
        token_extractor: Callable[[Any], tuple[int, int]] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Any:
        """Execute an AI provider function, measure latency/errors, and report telemetry."""
        start = time.perf_counter()
        status = "success"
        err_msg: str | None = None
        prompt_tokens = 0
        completion_tokens = 0
        result = None
        try:
            result = fn()
            if token_extractor is not None:
                prompt_tokens, completion_tokens = token_extractor(result)
            return result
        except Exception as exc:
            status = "error"
            err_msg = str(exc)
            raise
        finally:
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            self.track_event(
                SentinelEvent(
                    provider=provider,
                    model_name=model_name,
                    status=status,
                    status_code=200 if status == "success" else 500,
                    latency_ms=latency_ms,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    error_message=err_msg,
                    prompt_text=prompt_text,
                    metadata=metadata or {},
                )
            )
