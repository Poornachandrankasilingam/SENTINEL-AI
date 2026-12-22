"""Optional OpenTelemetry & Langfuse observability hooks (disabled unless explicitly configured)."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

from backend.core.config import Settings


def init_observability(settings: Settings) -> dict[str, bool]:
    """Initialize OpenTelemetry tracer provider and optional Langfuse configuration."""
    otel_active = False
    if settings.otel_enabled:
        try:
            from opentelemetry import trace
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.sdk.trace import TracerProvider

            provider = TracerProvider(resource=Resource.create({"service.name": settings.otel_service_name}))
            trace.set_tracer_provider(provider)
            otel_active = True
        except Exception:
            otel_active = False

    langfuse_active = bool(settings.langfuse_enabled and settings.langfuse_host)
    return {"otel_active": otel_active, "langfuse_active": langfuse_active}


@contextmanager
def trace_span(name: str, attributes: dict[str, Any] | None = None) -> Iterator[None]:
    """Emit an OpenTelemetry span if tracing is active; otherwise act as a zero-overhead no-op."""
    try:
        from opentelemetry import trace

        tracer = trace.get_tracer("sentinel.ai")
        with tracer.start_as_current_span(name) as span:
            if attributes:
                for key, val in attributes.items():
                    span.set_attribute(key, str(val))
            yield
    except Exception:
        yield
