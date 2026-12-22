import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  Activity,
  CheckCircle2,
  Cloud,
  Code2,
  Cpu,
  KeyRound,
  Plus,
  Power,
  RefreshCw,
  Trash2,
  XCircle
} from "lucide-react";
import type { SentinelApiClient } from "../lib/api";
import { ApiRequestError } from "../lib/api";
import type { Application, ConnectorCatalogEntry, Integration, User } from "../lib/types";

interface IntegrationsPageProps {
  api: SentinelApiClient;
  currentUser: User;
}

export function IntegrationsPage({ api, currentUser }: IntegrationsPageProps) {
  const [applications, setApplications] = useState<Application[]>([]);
  const [integrations, setIntegrations] = useState<Integration[]>([]);
  const [catalog, setCatalog] = useState<ConnectorCatalogEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [issuedSdkKey, setIssuedSdkKey] = useState<string | null>(null);

  // Add application form
  const [appName, setAppName] = useState("");
  const [appEnv, setAppEnv] = useState("local");
  const [appType, setAppType] = useState("llm_service");
  const [appRiskTier, setAppRiskTier] = useState("medium");

  // Add integration form
  const [selectedAppId, setSelectedAppId] = useState("");
  const [provider, setProvider] = useState("ollama");
  const [method, setMethod] = useState("sdk_python");
  const [endpointUrl, setEndpointUrl] = useState("http://127.0.0.1:11434");
  const [apiKey, setApiKey] = useState("");
  const [defaultModel, setDefaultModel] = useState("llama3.2");
  const [proxyAuthorized, setProxyAuthorized] = useState(false);

  const canModify = currentUser.role === "admin" || currentUser.role === "analyst";
  const isAdmin = currentUser.role === "admin";

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [apps, ints, cat] = await Promise.all([
        api.listApplications(),
        api.listIntegrations(),
        api.listConnectorCatalog()
      ]);
      setApplications(apps);
      setIntegrations(ints);
      setCatalog(cat);
      if (apps.length > 0) {
        setSelectedAppId((prev) => prev || apps[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to load integrations.");
    } finally {
      setLoading(false);
    }
  }, [api]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  function handleProviderChange(nextProvider: string) {
    setProvider(nextProvider);
    const meta = catalog.find((c) => c.provider === nextProvider);
    if (meta) {
      setEndpointUrl(meta.default_endpoint);
    }
  }

  async function handleCreateApp(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      const created = await api.createApplication({
        name: appName.trim(),
        environment: appEnv,
        app_type: appType,
        risk_tier: appRiskTier,
        store_raw_prompts: false,
        is_authorized_for_audit: true
      });
      setMessage(`Registered application '${created.name}'.`);
      setAppName("");
      setSelectedAppId(created.id);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to create application.");
    }
  }

  async function handleConnectIntegration(e: FormEvent) {
    e.preventDefault();
    if (!selectedAppId) {
      setError("Please register or select an AI application first.");
      return;
    }
    setError(null);
    setMessage(null);
    try {
      const res = await api.connectIntegration(selectedAppId, {
        provider,
        integration_method: method,
        endpoint_url: endpointUrl.trim() || undefined,
        api_key: apiKey.trim() || undefined,
        default_model: defaultModel.trim() || undefined,
        proxy_authorized: method === "proxy" ? true : proxyAuthorized,
        test_on_connect: true
      });
      if (res.sdk_ingestion_key) {
        setIssuedSdkKey(res.sdk_ingestion_key);
      }
      const probeMsg = res.connection_test ? ` (${res.connection_test.message})` : "";
      setMessage(`Connected ${provider} integration${probeMsg}`);
      setApiKey("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to connect integration.");
    }
  }

  async function handleTest(integrationId: string) {
    setError(null);
    setMessage(null);
    try {
      const res = await api.testIntegration(integrationId);
      setMessage(
        `${res.provider}: ${res.message} (${res.latency_ms} ms${
          res.discovered_models.length ? `, ${res.discovered_models.length} models discovered` : ""
        })`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Connection test failed.");
    }
  }

  async function handleToggle(integration: Integration) {
    setError(null);
    try {
      if (integration.is_enabled) {
        await api.disableIntegration(integration.id);
      } else {
        await api.enableIntegration(integration.id);
      }
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Toggle failed.");
    }
  }

  async function handleRotateKey(integrationId: string) {
    setError(null);
    try {
      const res = await api.rotateIntegrationKey(integrationId);
      setIssuedSdkKey(res.sdk_ingestion_key);
      setMessage("Issued a new SDK ingestion key (store securely; shown once).");
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Key rotation failed.");
    }
  }

  async function handleDeleteIntegration(integrationId: string) {
    setError(null);
    try {
      await api.deleteIntegration(integrationId);
      setMessage("Integration removed.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to remove integration.");
    }
  }

  const pythonSnippet = `from sentinel_ai_sdk import SentinelClient, SentinelEvent

client = SentinelClient(
    app_key="${issuedSdkKey ?? "sai_live_YOUR_GENERATED_KEY"}",
    endpoint="${api.getBaseUrl()}",
)
client.track_event(SentinelEvent(
    provider="${provider}",
    model_name="${defaultModel || "gpt-4o-mini"}",
    latency_ms=142.5,
    prompt_tokens=120,
    completion_tokens=48,
))`;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">AI Application &amp; Provider Integrations</h1>
          <p className="mt-1 text-xs text-slate-400">
            Explicitly authorize and connect cloud (OpenAI, Gemini, Claude, Azure AI) and local (Ollama, LM Studio, Hugging Face, vLLM) endpoints via SDK or proxy.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadAll()}
          className="flex items-center gap-1.5 rounded-lg border border-sentinel-border bg-sentinel-panel px-3 py-1.5 text-xs text-slate-300 hover:bg-sentinel-elevated"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          <span>Sync Status</span>
        </button>
      </div>

      {message && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-300">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-xs text-red-300">
          {error}
        </div>
      )}

      {issuedSdkKey && (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 text-xs">
          <div className="flex items-center gap-2 font-semibold text-amber-200">
            <KeyRound className="h-4 w-4" />
            <span>One-Time SDK Ingestion Key Generated</span>
          </div>
          <p className="mt-1 text-amber-100/80">
            Copy this key into your application environment. For security, SENTINEL AI stores only its SHA-256 hash.
          </p>
          <pre className="mt-2 overflow-x-auto rounded-lg border border-amber-500/30 bg-sentinel-bg px-3 py-2 font-mono text-amber-300">
            {issuedSdkKey}
          </pre>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        {canModify && (
          <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
            <h2 className="text-sm font-semibold text-white">1. Register AI Application</h2>
            <form onSubmit={handleCreateApp} className="mt-4 grid gap-3 sm:grid-cols-2">
              <input
                type="text"
                required
                minLength={2}
                value={appName}
                onChange={(e) => setAppName(e.target.value)}
                placeholder="Application Name (e.g. Support Copilot)"
                className="sm:col-span-2 rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white focus:border-blue-500 focus:outline-none"
              />
              <select
                value={appEnv}
                onChange={(e) => setAppEnv(e.target.value)}
                className="rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
              >
                <option value="local">local</option>
                <option value="development">development</option>
                <option value="staging">staging</option>
                <option value="production">production</option>
              </select>
              <select
                value={appType}
                onChange={(e) => setAppType(e.target.value)}
                className="rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
              >
                <option value="llm_service">llm_service</option>
                <option value="rag_pipeline">rag_pipeline</option>
                <option value="agent_workflow">agent_workflow</option>
                <option value="chatbot">chatbot</option>
                <option value="code_assistant">code_assistant</option>
              </select>
              <select
                value={appRiskTier}
                onChange={(e) => setAppRiskTier(e.target.value)}
                className="rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
              >
                <option value="low">low risk</option>
                <option value="medium">medium risk</option>
                <option value="high">high risk</option>
                <option value="critical">critical risk</option>
              </select>
              <button
                type="submit"
                className="flex items-center justify-center gap-1.5 rounded-lg bg-blue-600 px-3 py-2 text-xs font-medium text-white hover:bg-blue-500"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>Add Application</span>
              </button>
            </form>
          </div>
        )}

        {canModify && (
          <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
            <h2 className="text-sm font-semibold text-white">2. Connect Cloud or Local Provider</h2>
            <form onSubmit={handleConnectIntegration} className="mt-4 grid gap-3 sm:grid-cols-2">
              <select
                value={selectedAppId}
                onChange={(e) => setSelectedAppId(e.target.value)}
                className="rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
              >
                <option value="">Select application...</option>
                {applications.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} ({a.environment})
                  </option>
                ))}
              </select>

              <select
                value={provider}
                onChange={(e) => handleProviderChange(e.target.value)}
                className="rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
              >
                {catalog.map((c) => (
                  <option key={c.provider} value={c.provider}>
                    {c.display_name} [{c.deployment_type}]
                  </option>
                ))}
              </select>

              <select
                value={method}
                onChange={(e) => setMethod(e.target.value)}
                className="rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
              >
                <option value="sdk_python">Python SDK</option>
                <option value="sdk_js">JavaScript SDK</option>
                <option value="proxy">Authorized Monitoring Proxy</option>
              </select>

              <input
                type="text"
                value={defaultModel}
                onChange={(e) => setDefaultModel(e.target.value)}
                placeholder="Default Model (e.g. llama3.2 / gpt-4o)"
                className="rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
              />

              <input
                type="text"
                value={endpointUrl}
                onChange={(e) => setEndpointUrl(e.target.value)}
                placeholder="Endpoint URL"
                className="sm:col-span-2 rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 font-mono text-xs text-white"
              />

              <input
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder="Provider API Key (encrypted at rest; optional for local servers)"
                className="sm:col-span-2 rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
              />

              <label className="sm:col-span-2 flex items-center gap-2 text-xs text-slate-300">
                <input
                  type="checkbox"
                  checked={proxyAuthorized || method === "proxy"}
                  onChange={(e) => setProxyAuthorized(e.target.checked)}
                />
                <span>Explicitly authorize SENTINEL local proxy forwarding for this integration</span>
              </label>

              <button
                type="submit"
                className="sm:col-span-2 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-medium text-white hover:bg-emerald-500"
              >
                Connect &amp; Test Provider
              </button>
            </form>
          </div>
        )}
      </div>

      <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-white">Configured Integrations ({integrations.length})</h2>
          <span className="text-[11px] text-slate-400">
            Explicit SDK instrumentation, provider API connectors, or authorized proxy monitoring
          </span>
        </div>

        {loading ? (
          <div className="py-8 text-center text-xs text-slate-400">Loading integrations...</div>
        ) : integrations.length === 0 ? (
          <div className="mt-4 rounded-lg border border-dashed border-sentinel-border bg-sentinel-bg/50 p-6 text-center text-xs text-slate-400">
            No integrations configured yet. Add an application above and attach a cloud or local connector.
          </div>
        ) : (
          <div className="mt-4 space-y-3">
            {integrations.map((item) => {
              const app = applications.find((a) => a.id === item.application_id);
              const isLocal = ["ollama", "lm_studio", "huggingface", "vllm"].includes(item.provider);
              return (
                <div
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-sentinel-border bg-sentinel-bg/60 p-4 text-xs"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      {isLocal ? <Cpu className="h-4 w-4 text-cyan-400" /> : <Cloud className="h-4 w-4 text-blue-400" />}
                      <span className="font-semibold text-white">{app?.name ?? item.application_id}</span>
                      <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-200">
                        {item.provider}
                      </span>
                      <span className="rounded border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 font-mono text-[10px] text-blue-300">
                        {item.integration_method}
                      </span>
                    </div>
                    <div className="font-mono text-[11px] text-slate-400">{item.endpoint_url}</div>
                    <div className="flex items-center gap-3 text-[11px]">
                      <span className="flex items-center gap-1">
                        {item.health_status === "healthy" ? (
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                        ) : (
                          <XCircle className="h-3.5 w-3.5 text-amber-400" />
                        )}
                        <span className="text-slate-300">Health: {item.health_status}</span>
                      </span>
                      <span className="text-slate-500">•</span>
                      <span className={item.is_enabled ? "text-emerald-400" : "text-slate-500"}>
                        {item.is_enabled ? "Enabled" : "Disabled"}
                      </span>
                      {item.last_error && (
                        <span className="text-red-400">• {item.last_error}</span>
                      )}
                    </div>
                  </div>

                  {canModify && (
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={() => void handleTest(item.id)}
                        className="flex items-center gap-1 rounded border border-sentinel-border bg-sentinel-panel px-2.5 py-1 text-slate-200 hover:bg-sentinel-elevated"
                      >
                        <Activity className="h-3.5 w-3.5 text-cyan-400" />
                        <span>Test</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleToggle(item)}
                        className="flex items-center gap-1 rounded border border-sentinel-border bg-sentinel-panel px-2.5 py-1 text-slate-200 hover:bg-sentinel-elevated"
                      >
                        <Power className="h-3.5 w-3.5 text-amber-400" />
                        <span>{item.is_enabled ? "Disable" : "Enable"}</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleRotateKey(item.id)}
                        className="flex items-center gap-1 rounded border border-sentinel-border bg-sentinel-panel px-2.5 py-1 text-slate-200 hover:bg-sentinel-elevated"
                      >
                        <KeyRound className="h-3.5 w-3.5 text-blue-400" />
                        <span>Rotate SDK Key</span>
                      </button>
                      {isAdmin && (
                        <button
                          type="button"
                          onClick={() => void handleDeleteIntegration(item.id)}
                          className="flex items-center gap-1 rounded border border-red-500/30 bg-red-500/10 px-2.5 py-1 text-red-300 hover:bg-red-500/20"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          <span>Remove</span>
                        </button>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <Code2 className="h-4 w-4 text-blue-400" />
          <span>Python SDK Instrumentation Snippet</span>
        </div>
        <pre className="mt-3 overflow-x-auto rounded-lg border border-sentinel-border bg-sentinel-bg p-4 font-mono text-[11px] text-slate-200">
          {pythonSnippet}
        </pre>
      </div>
    </div>
  );
}
