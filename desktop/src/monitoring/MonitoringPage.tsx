import { useCallback, useEffect, useState } from "react";
import { Activity, AlertCircle, Cpu, Gauge, Play, RefreshCw, Zap } from "lucide-react";
import { Area, AreaChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { SentinelApiClient } from "../lib/api";
import { ApiRequestError } from "../lib/api";
import type {
  Application,
  MonitoringEvaluationResponse,
  MonitoringEvent,
  MonitoringOverviewMetrics,
  MonitoringUsageResponse,
  User
} from "../lib/types";

interface MonitoringPageProps {
  api: SentinelApiClient;
  currentUser: User;
}

export function MonitoringPage({ api, currentUser }: MonitoringPageProps) {
  const [applications, setApplications] = useState<Application[]>([]);
  const [selectedApp, setSelectedApp] = useState("");
  const [selectedProvider, setSelectedProvider] = useState("");
  const [windowRange, setWindowRange] = useState<"24h" | "7d" | "30d">("24h");
  const [metrics, setMetrics] = useState<MonitoringOverviewMetrics | null>(null);
  const [usage, setUsage] = useState<MonitoringUsageResponse | null>(null);
  const [events, setEvents] = useState<MonitoringEvent[]>([]);
  const [evaluation, setEvaluation] = useState<MonitoringEvaluationResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const canEvaluate = currentUser.role === "admin" || currentUser.role === "analyst";

  const loadMonitoring = useCallback(async () => {
    setLoading(true);
    setError(null);
    const now = new Date();
    const hours = windowRange === "24h" ? 24 : windowRange === "7d" ? 24 * 7 : 24 * 30;
    const startDate = new Date(now.getTime() - hours * 3600 * 1000).toISOString();

    const filterParams = {
      application_id: selectedApp || undefined,
      provider: selectedProvider || undefined,
      start_date: startDate,
      end_date: now.toISOString()
    };

    try {
      const [apps, ov, us, ev] = await Promise.all([
        api.listApplications(),
        api.metricsOverview(filterParams),
        api.metricsUsage({ ...filterParams, interval: windowRange === "24h" ? "hour" : "day" }),
        api.listEvents({ ...filterParams, limit: 50 })
      ]);
      setApplications(apps);
      setMetrics(ov);
      setUsage(us);
      setEvents(ev);
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to load monitoring metrics.");
    } finally {
      setLoading(false);
    }
  }, [api, selectedApp, selectedProvider, windowRange]);

  useEffect(() => {
    void loadMonitoring();
  }, [loadMonitoring]);

  async function handleRunAgent01() {
    setError(null);
    try {
      const res = await api.evaluateMonitoring(selectedApp || undefined);
      setEvaluation(res);
      await loadMonitoring();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to run Agent 01 evaluation.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">AI Application Monitoring</h1>
          <p className="mt-1 text-xs text-slate-400">
            Real-time API latency, token consumption, error rates, provider breakdown, and Agent 01 anomaly evaluation.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={selectedApp}
            onChange={(e) => setSelectedApp(e.target.value)}
            className="rounded-lg border border-sentinel-border bg-sentinel-panel px-3 py-1.5 text-xs text-slate-200"
          >
            <option value="">All Applications</option>
            {applications.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>

          <select
            value={selectedProvider}
            onChange={(e) => setSelectedProvider(e.target.value)}
            className="rounded-lg border border-sentinel-border bg-sentinel-panel px-3 py-1.5 text-xs text-slate-200"
          >
            <option value="">All Providers</option>
            <option value="openai">OpenAI</option>
            <option value="gemini">Gemini</option>
            <option value="anthropic">Claude</option>
            <option value="azure_ai">Azure AI</option>
            <option value="ollama">Ollama</option>
            <option value="lm_studio">LM Studio</option>
            <option value="huggingface">Hugging Face</option>
            <option value="vllm">vLLM</option>
          </select>

          <select
            value={windowRange}
            onChange={(e) => setWindowRange(e.target.value as "24h" | "7d" | "30d")}
            className="rounded-lg border border-sentinel-border bg-sentinel-panel px-3 py-1.5 text-xs text-slate-200"
          >
            <option value="24h">Last 24 Hours</option>
            <option value="7d">Last 7 Days</option>
            <option value="30d">Last 30 Days</option>
          </select>

          <button
            type="button"
            onClick={() => void loadMonitoring()}
            className="flex items-center gap-1.5 rounded-lg border border-sentinel-border bg-sentinel-panel px-3 py-1.5 text-xs text-slate-200 hover:bg-sentinel-elevated"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Refresh</span>
          </button>

          {canEvaluate && (
            <button
              type="button"
              onClick={() => void handleRunAgent01()}
              className="flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-500"
            >
              <Play className="h-3.5 w-3.5" />
              <span>Run Agent 01</span>
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-xs text-red-300">
          {error}
        </div>
      )}

      {evaluation && (
        <div className="rounded-xl border border-blue-500/30 bg-blue-500/10 p-4 text-xs">
          <div className="font-semibold text-blue-200">Agent 01 Evaluation: {evaluation.output.summary}</div>
          {evaluation.output.alerts.length > 0 && (
            <div className="mt-2 space-y-1.5">
              {evaluation.output.alerts.map((al, idx) => (
                <div key={idx} className="rounded border border-amber-500/30 bg-sentinel-bg/80 px-3 py-2 text-amber-200">
                  <span className="font-semibold uppercase">[{al.severity}]</span> {al.title} — {al.message}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Request Volume</span>
            <Activity className="h-4 w-4 text-blue-400" />
          </div>
          <div className="mt-2 font-mono text-2xl font-semibold text-white">{metrics?.total_requests ?? 0}</div>
        </div>
        <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Avg / P95 Latency</span>
            <Gauge className="h-4 w-4 text-cyan-400" />
          </div>
          <div className="mt-2 font-mono text-2xl font-semibold text-white">
            {metrics?.avg_latency_ms ?? 0} <span className="text-xs text-slate-400">/ {metrics?.p95_latency_ms ?? 0} ms</span>
          </div>
        </div>
        <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Total Tokens</span>
            <Zap className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 font-mono text-2xl font-semibold text-white">{metrics?.total_tokens ?? 0}</div>
        </div>
        <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Error Rate</span>
            <AlertCircle className="h-4 w-4 text-amber-400" />
          </div>
          <div className="mt-2 font-mono text-2xl font-semibold text-white">
            {((metrics?.error_rate ?? 0) * 100).toFixed(1)}%
          </div>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
          <h2 className="text-sm font-semibold text-white">Request Traffic &amp; Errors</h2>
          <div className="mt-4 h-60">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={usage?.series ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="bucket" stroke="#94A3B8" fontSize={10} />
                <YAxis allowDecimals={false} stroke="#94A3B8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: "#0B1120", borderColor: "#1E293B", fontSize: "12px" }} />
                <Area type="monotone" dataKey="request_count" stroke="#3B82F6" fill="#3B82F6" fillOpacity={0.2} />
                <Area type="monotone" dataKey="error_count" stroke="#EF4444" fill="#EF4444" fillOpacity={0.2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
          <h2 className="text-sm font-semibold text-white">Average Response Latency (ms)</h2>
          <div className="mt-4 h-60">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={usage?.series ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="bucket" stroke="#94A3B8" fontSize={10} />
                <YAxis stroke="#94A3B8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: "#0B1120", borderColor: "#1E293B", fontSize: "12px" }} />
                <Line type="monotone" dataKey="avg_latency_ms" stroke="#06B6D4" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
        <h2 className="text-sm font-semibold text-white">Connected AI Applications Health</h2>
        {(metrics?.application_health.length ?? 0) === 0 ? (
          <div className="mt-4 text-xs text-slate-400">No applications registered yet.</div>
        ) : (
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {metrics?.application_health.map((app) => (
              <div key={app.application_id} className="rounded-lg border border-sentinel-border bg-sentinel-bg/60 p-4 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-white">{app.application_name}</span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] uppercase text-slate-200">
                    {app.health_status}
                  </span>
                </div>
                <div className="mt-2 grid grid-cols-2 gap-2 font-mono text-[11px] text-slate-400">
                  <div>Requests: {app.request_count}</div>
                  <div>Latency: {app.avg_latency_ms} ms</div>
                  <div>Tokens: {app.total_tokens}</div>
                  <div>Error Rate: {(app.error_rate * 100).toFixed(1)}%</div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <Cpu className="h-4 w-4 text-cyan-400" />
          <span>Event History ({events.length})</span>
        </div>

        {loading && events.length === 0 ? (
          <div className="py-8 text-center text-xs text-slate-400">Loading events...</div>
        ) : events.length === 0 ? (
          <div className="mt-4 rounded-lg border border-dashed border-sentinel-border bg-sentinel-bg/50 p-6 text-center text-xs text-slate-400">
            No telemetry events match the selected filters.
          </div>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-sentinel-border text-slate-400">
                <tr>
                  <th className="pb-2 font-medium">Timestamp</th>
                  <th className="pb-2 font-medium">Provider / Model</th>
                  <th className="pb-2 font-medium">Status</th>
                  <th className="pb-2 font-medium">Latency</th>
                  <th className="pb-2 font-medium">Tokens</th>
                  <th className="pb-2 font-medium">Redacted Preview</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-sentinel-border">
                {events.map((ev) => (
                  <tr key={ev.id}>
                    <td className="py-2.5 font-mono text-[11px] text-slate-400">
                      {new Date(ev.timestamp).toLocaleString()}
                    </td>
                    <td className="py-2.5 text-slate-200">
                      {ev.provider} / <span className="font-mono text-slate-400">{ev.model_name}</span>
                    </td>
                    <td className="py-2.5 font-mono">{ev.status}</td>
                    <td className="py-2.5 font-mono">{ev.latency_ms} ms</td>
                    <td className="py-2.5 font-mono">{ev.total_tokens}</td>
                    <td className="max-w-xs truncate py-2.5 text-slate-400">{ev.sanitized_preview || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
