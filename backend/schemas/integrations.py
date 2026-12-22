"""Pydantic schemas for Applications, Integrations, and Model Registry."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

EnvironmentType = Literal["local", "development", "staging", "production"]
AppType = Literal["llm_service", "rag_pipeline", "agent_workflow", "chatbot", "code_assistant", "custom"]
RiskTierType = Literal["low", "medium", "high", "critical"]
ProviderType = Literal[
    "openai",
    "gemini",
    "anthropic",
    "azure_ai",
    "ollama",
    "lm_studio",
    "huggingface",
    "vllm",
    "custom",
]
IntegrationMethodType = Literal["sdk_python", "sdk_js", "proxy"]


class ApplicationCreate(BaseModel):
    """Register a new AI application for monitoring and authorized auditing."""

    name: str = Field(min_length=2, max_length=128)
    slug: str | None = Field(default=None, min_length=2, max_length=128, pattern=r"^[a-z0-9-]+$")
    environment: EnvironmentType = "local"
    app_type: AppType = "llm_service"
    description: str | None = Field(default=None, max_length=1000)
    owner: str | None = Field(default=None, max_length=128)
    risk_tier: RiskTierType = "medium"
    store_raw_prompts: bool = False
    is_authorized_for_audit: bool = True


class ApplicationUpdate(BaseModel):
    """Update application metadata and security preferences."""

    name: str | None = Field(default=None, min_length=2, max_length=128)
    environment: EnvironmentType | None = None
    app_type: AppType | None = None
    description: str | None = Field(default=None, max_length=1000)
    owner: str | None = Field(default=None, max_length=128)
    status: Literal["active", "paused", "isolated", "archived"] | None = None
    risk_tier: RiskTierType | None = None
    store_raw_prompts: bool | None = None
    is_authorized_for_audit: bool | None = None


class ConnectIntegrationRequest(BaseModel):
    """Attach and configure a cloud/local AI provider integration on an application."""

    provider: ProviderType
    integration_method: IntegrationMethodType = "sdk_python"
    endpoint_url: str | None = Field(default=None, max_length=512)
    api_key: str | None = Field(default=None, max_length=512)
    default_model: str | None = Field(default=None, max_length=128)
    proxy_authorized: bool = False
    authorized_monitoring: bool = True
    test_on_connect: bool = True
    config: dict[str, Any] = Field(default_factory=dict)


class IntegrationUpdateRequest(BaseModel):
    """Update integration configuration without exposing stored secrets."""

    endpoint_url: str | None = Field(default=None, max_length=512)
    api_key: str | None = Field(default=None, max_length=512)
    integration_method: IntegrationMethodType | None = None
    proxy_authorized: bool | None = None
    config: dict[str, Any] | None = None


class IntegrationResponse(BaseModel):
    """Sanitized integration record (never returns raw API keys)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    application_id: str
    provider: str
    integration_method: str
    endpoint_url: str | None
    has_credentials: bool
    has_sdk_key: bool
    is_enabled: bool
    health_status: str
    last_checked_at: datetime | None
    last_error: str | None
    config_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ConnectIntegrationResponse(BaseModel):
    """Result of connecting an integration, including one-time SDK ingestion key."""

    integration: IntegrationResponse
    sdk_ingestion_key: str | None = None
    connection_test: dict[str, Any] | None = None


class ConnectionTestResponse(BaseModel):
    """Provider connectivity check response."""

    integration_id: str
    provider: str
    reachable: bool
    health_status: str
    latency_ms: float
    discovered_models: list[str] = Field(default_factory=list)
    message: str


class ModelRegistryResponse(BaseModel):
    """Registered AI model metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    application_id: str
    integration_id: str | None
    provider: str
    model_name: str
    deployment_type: str
    status: str
    context_window: int | None
    created_at: datetime


class ApplicationResponse(BaseModel):
    """Application summary returned by list/create/update endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    slug: str
    environment: str
    app_type: str
    description: str | None
    owner: str | None
    status: str
    risk_tier: str
    store_raw_prompts: bool
    is_authorized_for_audit: bool
    created_at: datetime
    updated_at: datetime


class ApplicationDetailResponse(ApplicationResponse):
    """Application with attached integrations and registered models."""

    integrations: list[IntegrationResponse] = Field(default_factory=list)
    models: list[ModelRegistryResponse] = Field(default_factory=list)


class ConnectorCatalogEntry(BaseModel):
    """Describes a supported cloud or local AI provider connector."""

    provider: str
    display_name: str
    deployment_type: Literal["cloud", "local"]
    default_endpoint: str
    requires_api_key: bool
    supported_methods: list[str]
    monitoring_notes: str
