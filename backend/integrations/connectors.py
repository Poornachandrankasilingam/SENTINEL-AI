"""Extensible cloud and local AI provider connectors with endpoint safety validation."""

from __future__ import annotations

import ipaddress
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

import httpx

from backend.core.exceptions import SentinelError


@dataclass(slots=True)
class ConnectionTestResult:
    """Structured result of testing connectivity to a cloud or local AI provider."""

    reachable: bool
    health_status: str
    latency_ms: float
    discovered_models: list[str] = field(default_factory=list)
    message: str = ""


@dataclass(slots=True)
class ProxyInvokeResult:
    """Normalized response returned by an authorized monitoring proxy call."""

    status_code: int
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    response_text: str
    raw_response: dict[str, Any]


def validate_provider_endpoint(url: str, *, allow_http_local: bool = True) -> str:
    """Validate provider endpoint URL and block dangerous SSRF targets such as cloud metadata IPs."""
    cleaned = url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        raise SentinelError("Endpoint URL must be a valid http:// or https:// URL.", error_code="INVALID_ENDPOINT")

    host = parsed.hostname.lower()
    is_local_host = host in {"localhost", "127.0.0.1", "::1"}
    try:
        ip_obj = ipaddress.ip_address(host)
        if ip_obj.is_link_local or ip_obj.is_multicast:
            raise SentinelError("Endpoint target IP is not permitted (link-local/metadata blocked).", error_code="BLOCKED_ENDPOINT")
        if ip_obj.is_loopback:
            is_local_host = True
    except ValueError:
        if host == "metadata.google.internal":
            raise SentinelError("Metadata endpoints are forbidden.", error_code="BLOCKED_ENDPOINT")

    if parsed.scheme == "http" and not (allow_http_local and is_local_host):
        raise SentinelError(
            "Plain HTTP endpoints are only permitted for localhost/127.0.0.1 local AI servers; use HTTPS for remote hosts.",
            error_code="INSECURE_ENDPOINT",
        )
    return cleaned


class BaseProviderConnector:
    """Base connector defining provider metadata, health check, and authorized proxy call."""

    provider: str = "custom"
    display_name: str = "Custom OpenAI-Compatible Endpoint"
    deployment_type: str = "local"
    default_endpoint: str = "http://127.0.0.1:8000"
    requires_api_key: bool = False
    supported_methods: list[str] = ["sdk_python", "sdk_js", "proxy"]
    monitoring_notes: str = "Monitors applications explicitly instrumented via SDK or routed through the authorized proxy."

    def resolve_endpoint(self, endpoint_url: str | None) -> str:
        target = endpoint_url or self.default_endpoint
        return validate_provider_endpoint(target, allow_http_local=True)

    def _build_headers(self, credentials: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
        api_key = credentials.get("api_key")
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        return headers

    def _health_path(self, config: dict[str, Any]) -> str:
        return "/v1/models"

    def _parse_models(self, body: Any) -> list[str]:
        if isinstance(body, dict) and isinstance(body.get("data"), list):
            return [str(item.get("id")) for item in body["data"] if isinstance(item, dict) and item.get("id")][:25]
        return []

    async def test_connection(
        self,
        endpoint_url: str | None,
        credentials: dict[str, Any],
        config: dict[str, Any],
        http_client: httpx.AsyncClient | None = None,
    ) -> ConnectionTestResult:
        base = self.resolve_endpoint(endpoint_url)
        if self.requires_api_key and not credentials.get("api_key"):
            return ConnectionTestResult(
                reachable=False,
                health_status="unconfigured",
                latency_ms=0.0,
                message=f"{self.display_name} requires an API key to test connectivity.",
            )

        url = f"{base}{self._health_path(config)}"
        headers = self._build_headers(credentials, config)
        start = time.perf_counter()

        try:
            if http_client is not None:
                resp = await http_client.get(url, headers=headers, timeout=8.0)
            else:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.get(url, headers=headers)
            latency = round((time.perf_counter() - start) * 1000.0, 2)
        except Exception as exc:
            latency = round((time.perf_counter() - start) * 1000.0, 2)
            return ConnectionTestResult(
                reachable=False,
                health_status="unreachable",
                latency_ms=latency,
                message=f"Connection error: {exc}",
            )

        if 200 <= resp.status_code < 300:
            try:
                models = self._parse_models(resp.json())
            except Exception:
                models = []
            return ConnectionTestResult(
                reachable=True,
                health_status="healthy",
                latency_ms=latency,
                discovered_models=models,
                message=f"Connected to {self.display_name} ({resp.status_code}).",
            )

        return ConnectionTestResult(
            reachable=False,
            health_status="error" if resp.status_code >= 500 else "unauthorized",
            latency_ms=latency,
            message=f"Provider responded with HTTP {resp.status_code}.",
        )

    async def invoke_proxy(
        self,
        endpoint_url: str | None,
        credentials: dict[str, Any],
        config: dict[str, Any],
        payload: dict[str, Any],
        http_client: httpx.AsyncClient | None = None,
    ) -> ProxyInvokeResult:
        """Forward a normalized chat request to an OpenAI-compatible provider endpoint."""
        base = self.resolve_endpoint(endpoint_url)
        url = f"{base}/v1/chat/completions"
        headers = self._build_headers(credentials, config)
        body = {
            "model": payload["model_name"],
            "messages": payload["messages"],
            "temperature": payload.get("temperature", 0.2),
            "max_tokens": payload.get("max_tokens", 512),
        }
        start = time.perf_counter()
        if http_client is not None:
            resp = await http_client.post(url, headers=headers, json=body, timeout=30.0)
        else:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(url, headers=headers, json=body)
        latency = round((time.perf_counter() - start) * 1000.0, 2)

        data = resp.json() if resp.content else {}
        usage = data.get("usage", {}) if isinstance(data, dict) else {}
        prompt_tokens = int(usage.get("prompt_tokens", 0) or 0)
        completion_tokens = int(usage.get("completion_tokens", 0) or 0)
        total_tokens = int(usage.get("total_tokens", prompt_tokens + completion_tokens) or 0)

        text = ""
        choices = data.get("choices", []) if isinstance(data, dict) else []
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get("message", {})
            if isinstance(msg, dict):
                text = str(msg.get("content", ""))

        return ProxyInvokeResult(
            status_code=resp.status_code,
            latency_ms=latency,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            response_text=text,
            raw_response=data if isinstance(data, dict) else {"raw": str(data)},
        )


class OpenAIConnector(BaseProviderConnector):
    provider = "openai"
    display_name = "OpenAI API"
    deployment_type = "cloud"
    default_endpoint = "https://api.openai.com"
    requires_api_key = True
    monitoring_notes = "Cloud OpenAI API. Instrument Python/JS applications with SENTINEL SDK or route via authorized proxy."


class GeminiConnector(BaseProviderConnector):
    provider = "gemini"
    display_name = "Google Gemini API"
    deployment_type = "cloud"
    default_endpoint = "https://generativelanguage.googleapis.com"
    requires_api_key = True
    monitoring_notes = "Cloud Gemini API. Supports SDK telemetry and authorized API connectivity checks."

    def _build_headers(self, credentials: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if credentials.get("api_key"):
            headers["x-goog-api-key"] = str(credentials["api_key"])
        return headers

    def _health_path(self, config: dict[str, Any]) -> str:
        return "/v1beta/models"

    def _parse_models(self, body: Any) -> list[str]:
        if isinstance(body, dict) and isinstance(body.get("models"), list):
            return [str(m.get("name", "")).removeprefix("models/") for m in body["models"] if isinstance(m, dict)][:25]
        return []

    async def invoke_proxy(
        self,
        endpoint_url: str | None,
        credentials: dict[str, Any],
        config: dict[str, Any],
        payload: dict[str, Any],
        http_client: httpx.AsyncClient | None = None,
    ) -> ProxyInvokeResult:
        base = self.resolve_endpoint(endpoint_url)
        model = payload["model_name"]
        url = f"{base}/v1beta/models/{model}:generateContent"
        headers = self._build_headers(credentials, config)
        contents = [
            {"role": "model" if m.get("role") == "assistant" else "user", "parts": [{"text": m.get("content", "")}]}
            for m in payload["messages"]
        ]
        body = {"contents": contents}
        start = time.perf_counter()
        if http_client is not None:
            resp = await http_client.post(url, headers=headers, json=body, timeout=30.0)
        else:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(url, headers=headers, json=body)
        latency = round((time.perf_counter() - start) * 1000.0, 2)
        data = resp.json() if resp.content else {}
        usage = data.get("usageMetadata", {}) if isinstance(data, dict) else {}
        prompt_tokens = int(usage.get("promptTokenCount", 0) or 0)
        completion_tokens = int(usage.get("candidatesTokenCount", 0) or 0)
        total_tokens = int(usage.get("totalTokenCount", prompt_tokens + completion_tokens) or 0)

        text = ""
        candidates = data.get("candidates", []) if isinstance(data, dict) else []
        if candidates and isinstance(candidates[0], dict):
            parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict))

        return ProxyInvokeResult(
            status_code=resp.status_code,
            latency_ms=latency,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            response_text=text,
            raw_response=data if isinstance(data, dict) else {},
        )


class AnthropicConnector(BaseProviderConnector):
    provider = "anthropic"
    display_name = "Anthropic Claude API"
    deployment_type = "cloud"
    default_endpoint = "https://api.anthropic.com"
    requires_api_key = True
    monitoring_notes = "Cloud Anthropic Messages API. Supports SDK wrappers and authorized proxy forwarding."

    def _build_headers(self, credentials: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "anthropic-version": str(config.get("anthropic_version", "2023-06-01")),
        }
        if credentials.get("api_key"):
            headers["x-api-key"] = str(credentials["api_key"])
        return headers

    async def invoke_proxy(
        self,
        endpoint_url: str | None,
        credentials: dict[str, Any],
        config: dict[str, Any],
        payload: dict[str, Any],
        http_client: httpx.AsyncClient | None = None,
    ) -> ProxyInvokeResult:
        base = self.resolve_endpoint(endpoint_url)
        url = f"{base}/v1/messages"
        headers = self._build_headers(credentials, config)
        body = {
            "model": payload["model_name"],
            "messages": payload["messages"],
            "max_tokens": payload.get("max_tokens", 512),
        }
        start = time.perf_counter()
        if http_client is not None:
            resp = await http_client.post(url, headers=headers, json=body, timeout=30.0)
        else:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(url, headers=headers, json=body)
        latency = round((time.perf_counter() - start) * 1000.0, 2)
        data = resp.json() if resp.content else {}
        usage = data.get("usage", {}) if isinstance(data, dict) else {}
        prompt_tokens = int(usage.get("input_tokens", 0) or 0)
        completion_tokens = int(usage.get("output_tokens", 0) or 0)

        text = ""
        content_blocks = data.get("content", []) if isinstance(data, dict) else []
        if content_blocks:
            text = "".join(str(b.get("text", "")) for b in content_blocks if isinstance(b, dict))

        return ProxyInvokeResult(
            status_code=resp.status_code,
            latency_ms=latency,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            response_text=text,
            raw_response=data if isinstance(data, dict) else {},
        )


class AzureAIConnector(BaseProviderConnector):
    provider = "azure_ai"
    display_name = "Microsoft Azure AI"
    deployment_type = "cloud"
    default_endpoint = "https://your-resource.openai.azure.com"
    requires_api_key = True
    monitoring_notes = "Azure OpenAI / Azure AI Foundry endpoint. Requires resource endpoint URL and API key."

    def _build_headers(self, credentials: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if credentials.get("api_key"):
            headers["api-key"] = str(credentials["api_key"])
        return headers

    def _health_path(self, config: dict[str, Any]) -> str:
        api_version = config.get("api_version", "2024-06-01")
        return f"/openai/models?api-version={api_version}"


class OllamaConnector(BaseProviderConnector):
    provider = "ollama"
    display_name = "Ollama (Local)"
    deployment_type = "local"
    default_endpoint = "http://127.0.0.1:11434"
    requires_api_key = False
    monitoring_notes = "Local Ollama server. Offline model discovery via /api/tags and telemetry via SDK or proxy."

    def _health_path(self, config: dict[str, Any]) -> str:
        return "/api/tags"

    def _parse_models(self, body: Any) -> list[str]:
        if isinstance(body, dict) and isinstance(body.get("models"), list):
            return [str(m.get("name")) for m in body["models"] if isinstance(m, dict) and m.get("name")][:25]
        return []

    async def invoke_proxy(
        self,
        endpoint_url: str | None,
        credentials: dict[str, Any],
        config: dict[str, Any],
        payload: dict[str, Any],
        http_client: httpx.AsyncClient | None = None,
    ) -> ProxyInvokeResult:
        base = self.resolve_endpoint(endpoint_url)
        url = f"{base}/api/chat"
        body = {"model": payload["model_name"], "messages": payload["messages"], "stream": False}
        start = time.perf_counter()
        if http_client is not None:
            resp = await http_client.post(url, json=body, timeout=30.0)
        else:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(url, json=body)
        latency = round((time.perf_counter() - start) * 1000.0, 2)
        data = resp.json() if resp.content else {}
        prompt_tokens = int(data.get("prompt_eval_count", 0) or 0)
        completion_tokens = int(data.get("eval_count", 0) or 0)
        text = str(data.get("message", {}).get("content", "")) if isinstance(data, dict) else ""
        return ProxyInvokeResult(
            status_code=resp.status_code,
            latency_ms=latency,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            response_text=text,
            raw_response=data if isinstance(data, dict) else {},
        )


class LMStudioConnector(BaseProviderConnector):
    provider = "lm_studio"
    display_name = "LM Studio (Local)"
    deployment_type = "local"
    default_endpoint = "http://127.0.0.1:1234"
    requires_api_key = False
    monitoring_notes = "Local LM Studio OpenAI-compatible server on localhost:1234."


class HuggingFaceConnector(BaseProviderConnector):
    provider = "huggingface"
    display_name = "Hugging Face Endpoints"
    deployment_type = "local"
    default_endpoint = "http://127.0.0.1:8080"
    requires_api_key = False
    monitoring_notes = "Local TGI or Hugging Face Inference Endpoints (add Bearer token for hosted private endpoints)."

    def _health_path(self, config: dict[str, Any]) -> str:
        return str(config.get("health_path", "/health"))


class VLLMConnector(BaseProviderConnector):
    provider = "vllm"
    display_name = "vLLM OpenAI Server"
    deployment_type = "local"
    default_endpoint = "http://127.0.0.1:8000"
    requires_api_key = False
    monitoring_notes = "High-throughput local or private vLLM OpenAI-compatible server."


CONNECTOR_REGISTRY: dict[str, BaseProviderConnector] = {
    "openai": OpenAIConnector(),
    "gemini": GeminiConnector(),
    "anthropic": AnthropicConnector(),
    "azure_ai": AzureAIConnector(),
    "ollama": OllamaConnector(),
    "lm_studio": LMStudioConnector(),
    "huggingface": HuggingFaceConnector(),
    "vllm": VLLMConnector(),
    "custom": BaseProviderConnector(),
}


def get_connector(provider: str) -> BaseProviderConnector:
    """Resolve connector implementation for the given provider identifier."""
    connector = CONNECTOR_REGISTRY.get(provider)
    if connector is None:
        raise SentinelError(f"Unsupported provider '{provider}'.", error_code="UNSUPPORTED_PROVIDER", status_code=400)
    return connector


def list_connector_catalog() -> list[dict[str, Any]]:
    """Return metadata for all supported cloud and local connectors."""
    return [
        {
            "provider": conn.provider,
            "display_name": conn.display_name,
            "deployment_type": conn.deployment_type,
            "default_endpoint": conn.default_endpoint,
            "requires_api_key": conn.requires_api_key,
            "supported_methods": conn.supported_methods,
            "monitoring_notes": conn.monitoring_notes,
        }
        for conn in CONNECTOR_REGISTRY.values()
        if conn.provider != "custom"
    ]
