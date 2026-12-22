import { useCallback, useEffect, useState } from "react";
import { Bot, Play, Power, Shield } from "lucide-react";
import type { SentinelApiClient } from "../lib/api";
import { ApiRequestError } from "../lib/api";
import type { AgentDetail, AgentRunItem, Application, User } from "../lib/types";

interface AgentsPageProps {
  api: SentinelApiClient;
  currentUser: User;
}

export function AgentsPage({ api, currentUser }: AgentsPageProps) {
  const [agents, setAgents] = useState<AgentDetail[]>([]);
  const [selectedAgent, setSelectedAgent] = useState<AgentDetail | null>(null);
  const [runs, setRuns] = useState<AgentRunItem[]>([]);
  const [apps, setApps] = useState<Application[]>([]);
  const [targetAppId, setTargetAppId] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isAdmin = currentUser.role === "admin";
  const canRun = currentUser.role === "admin" || currentUser.role === "analyst";

  const loadData = useCallback(async () => {
    try {
      const [agentRows, appRows] = await Promise.all([api.listAgents(), api.listApplications()]);
      setAgents(agentRows);
      setApps(appRows);
      if (agentRows.length > 0) {
        setSelectedAgent((prev) => prev ?? agentRows[0]);
      }
      if (appRows.length > 0) {
        setTargetAppId((prev) => prev || appRows[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to load agents.");
    }
  }, [api]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    if (!selectedAgent) return;
    void api.listAgentRuns(selectedAgent.id).then(setRuns).catch(() => setRuns([]));
  }, [api, selectedAgent]);

  async function handleToggle(agent: AgentDetail) {
    setError(null);
    setMessage(null);
    try {
      const updated = await api.updateAgentSettings(agent.id, { is_enabled: !agent.is_enabled });
      setMessage(`${updated.name} is now ${updated.is_enabled ? "enabled" : "disabled"}.`);
      setSelectedAgent(updated);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to toggle agent.");
    }
  }

  async function handleRun(agent: AgentDetail) {
    setError(null);
    setMessage(null);
    try {
      const res = await api.runAgent(agent.id, { application_id: targetAppId || undefined });
      setMessage(`Executed ${agent.name} (run ${res.run_id}).`);
      setRuns(await api.listAgentRuns(agent.id));
      await loadData();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Agent execution failed.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">AI Agent Management</h1>
          <p className="mt-1 text-xs text-slate-400">
            Control, configure, and inspect least-privilege execution traces for all five core SENTINEL AI agents.
          </p>
        </div>

        <select
          value={targetAppId}
          onChange={(e) => setTargetAppId(e.target.value)}
          className="rounded-lg border border-sentinel-border bg-sentinel-panel px-3 py-1.5 text-xs text-slate-200"
        >
          <option value="">Global / No App Scope</option>
          {apps.map((a) => (
            <option key={a.id} value={a.id}>
              Target: {a.name}
            </option>
          ))}
        </select>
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

      <div className="grid gap-4 lg:grid-cols-2">
        {agents.map((agent) => {
          const successRate =
            agent.total_runs > 0 ? Math.round((agent.success_count / agent.total_runs) * 100) : 100;
          const isSelected = selectedAgent?.id === agent.id;
          return (
            <div
              key={agent.id}
              onClick={() => setSelectedAgent(agent)}
              className={`cursor-pointer rounded-xl border p-5 transition ${
                isSelected
                  ? "border-blue-500/50 bg-sentinel-elevated"
                  : "border-sentinel-border bg-sentinel-panel hover:border-slate-700"
              }`}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-blue-500/30 bg-blue-500/10 text-blue-400">
                    <Bot className="h-5 w-5" />
                  </div>
                  <div>
                    <div className="text-sm font-semibold text-white">{agent.name}</div>
                    <div className="font-mono text-[11px] text-slate-400">{agent.code}</div>
                  </div>
                </div>
                <span
                  className={`rounded px-2 py-0.5 font-mono text-[11px] uppercase ${
                    agent.is_enabled
                      ? "border border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                      : "border border-slate-700 bg-slate-800 text-slate-400"
                  }`}
                >
                  {agent.is_enabled ? agent.status : "disabled"}
                </span>
              </div>

              <p className="mt-3 text-xs leading-relaxed text-slate-300">{agent.description}</p>

              <div className="mt-4 grid grid-cols-3 gap-2 rounded-lg border border-sentinel-border bg-sentinel-bg/60 p-2.5 font-mono text-[11px] text-slate-300">
                <div>Runs: {agent.total_runs}</div>
                <div>Success: {successRate}%</div>
                <div>Errors: {agent.failure_count}</div>
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-1.5">
                {agent.permissions_json.map((perm) => (
                  <span
                    key={perm}
                    className="inline-flex items-center gap-1 rounded border border-sentinel-border bg-sentinel-bg px-2 py-0.5 font-mono text-[10px] text-slate-400"
                  >
                    <Shield className="h-2.5 w-2.5 text-cyan-400" />
                    {perm}
                  </span>
                ))}
              </div>

              <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-sentinel-border pt-3 text-xs">
                <span className="text-[11px] text-slate-500">
                  Last run: {agent.last_run_at ? new Date(agent.last_run_at).toLocaleString() : "Never"}
                </span>
                <div className="flex items-center gap-2" onClick={(e) => e.stopPropagation()}>
                  {canRun && agent.is_enabled && (
                    <button
                      type="button"
                      onClick={() => void handleRun(agent)}
                      className="flex items-center gap-1 rounded bg-blue-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-blue-500"
                    >
                      <Play className="h-3 w-3" />
                      <span>Run</span>
                    </button>
                  )}
                  {isAdmin && (
                    <button
                      type="button"
                      onClick={() => void handleToggle(agent)}
                      className="flex items-center gap-1 rounded border border-sentinel-border bg-sentinel-bg px-2.5 py-1 text-[11px] text-slate-200 hover:bg-sentinel-elevated"
                    >
                      <Power className="h-3 w-3 text-amber-400" />
                      <span>{agent.is_enabled ? "Disable" : "Enable"}</span>
                    </button>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {selectedAgent && (
        <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
          <h2 className="text-sm font-semibold text-white">
            Execution Trace History — {selectedAgent.name}
          </h2>
          {runs.length === 0 ? (
            <div className="mt-3 text-xs text-slate-400">No executions recorded for this agent yet.</div>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-sentinel-border text-slate-400">
                  <tr>
                    <th className="pb-2">Started</th>
                    <th className="pb-2">Status</th>
                    <th className="pb-2">Duration</th>
                    <th className="pb-2">Trace ID</th>
                    <th className="pb-2">Summary</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-sentinel-border">
                  {runs.map((r) => (
                    <tr key={r.id}>
                      <td className="py-2 font-mono text-[11px] text-slate-400">
                        {new Date(r.started_at).toLocaleString()}
                      </td>
                      <td className="py-2 font-mono">{r.status}</td>
                      <td className="py-2 font-mono">{r.duration_ms ?? 0} ms</td>
                      <td className="py-2 font-mono text-[11px] text-slate-500">{r.trace_id?.slice(0, 12)}</td>
                      <td className="py-2 text-slate-300">
                        {String((r.output_summary_json as { summary?: string })?.summary ?? r.error_message ?? "—")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
