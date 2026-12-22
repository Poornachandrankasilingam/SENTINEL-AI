import { useCallback, useEffect, useState, type FormEvent } from "react";
import { AlertTriangle, Play, ShieldAlert } from "lucide-react";
import type { SentinelApiClient } from "../lib/api";
import { ApiRequestError } from "../lib/api";
import type { Application, IncidentItem, User } from "../lib/types";

interface IncidentsPageProps {
  api: SentinelApiClient;
  currentUser: User;
}

export function IncidentsPage({ api, currentUser }: IncidentsPageProps) {
  const [incidents, setIncidents] = useState<IncidentItem[]>([]);
  const [apps, setApps] = useState<Application[]>([]);
  const [selected, setSelected] = useState<IncidentItem | null>(null);
  const [orchAppId, setOrchAppId] = useState("");
  const [orchPrompt, setOrchPrompt] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const canModify = currentUser.role === "admin" || currentUser.role === "analyst";

  const loadData = useCallback(async () => {
    try {
      const [incRows, appRows] = await Promise.all([api.listIncidents(), api.listApplications()]);
      setIncidents(incRows);
      setApps(appRows);
      if (incRows.length > 0) {
        setSelected((prev) => prev ?? incRows[0]);
      }
      if (appRows.length > 0) {
        setOrchAppId((prev) => prev || appRows[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to load incidents.");
    }
  }, [api]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleOrchestrate(e: FormEvent) {
    e.preventDefault();
    if (!orchAppId) {
      setError("Select an application first.");
      return;
    }
    setError(null);
    setMessage(null);
    try {
      const res = await api.runOrchestration({
        application_id: orchAppId,
        prompt_text: orchPrompt
      });
      setMessage(
        `LangGraph Engine executed [${(res.agents_executed as string[] | undefined)?.join(", ")}]` +
          (res.incident_id ? ` -> created incident & HITL approval proposal.` : " -> no escalation needed.")
      );
      await loadData();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Orchestration failed.");
    }
  }

  async function handleInvestigate(incidentId: string) {
    setError(null);
    try {
      const res = await api.investigateIncident(incidentId);
      setSelected(res.incident);
      setMessage(String(res.agent_output.summary ?? "Investigation updated."));
      await loadData();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Incident investigation failed.");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Incident Management</h1>
        <p className="mt-1 text-xs text-slate-400">
          Correlated multi-agent incidents investigated by the LangGraph Central Intelligence Engine and Agent 04.
        </p>
      </div>

      {message && (
        <div className="rounded-lg border border-blue-500/40 bg-blue-500/10 px-4 py-2.5 text-xs text-blue-200">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-xs text-red-300">
          {error}
        </div>
      )}

      {canModify && (
        <form onSubmit={handleOrchestrate} className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
          <div className="text-sm font-semibold text-white">Run LangGraph Central Intelligence Investigation</div>
          <div className="mt-3 grid gap-3 sm:grid-cols-4">
            <select
              value={orchAppId}
              onChange={(e) => setOrchAppId(e.target.value)}
              className="rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
            >
              <option value="">Select application...</option>
              {apps.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
            <input
              type="text"
              required
              value={orchPrompt}
              onChange={(e) => setOrchPrompt(e.target.value)}
              placeholder="Enter suspicious event payload to route across Agents 01 -> 02 -> 04..."
              className="sm:col-span-2 rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
            />
            <button
              type="submit"
              className="flex items-center justify-center gap-1.5 rounded-lg bg-blue-600 px-3 py-2 text-xs font-medium text-white hover:bg-blue-500"
            >
              <Play className="h-3.5 w-3.5" />
              <span>Execute Graph</span>
            </button>
          </div>
        </form>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5 lg:col-span-2">
          <h2 className="text-sm font-semibold text-white">Correlated Incidents ({incidents.length})</h2>
          {incidents.length === 0 ? (
            <div className="mt-4 rounded-lg border border-dashed border-sentinel-border bg-sentinel-bg/50 p-8 text-center text-xs text-slate-400">
              No correlated incidents recorded yet.
            </div>
          ) : (
            <div className="mt-4 space-y-2.5">
              {incidents.map((inc) => (
                <button
                  key={inc.id}
                  type="button"
                  onClick={() => setSelected(inc)}
                  className={`w-full rounded-lg border p-3.5 text-left text-xs transition ${
                    selected?.id === inc.id
                      ? "border-blue-500/50 bg-sentinel-elevated"
                      : "border-sentinel-border bg-sentinel-bg/60 hover:border-slate-700"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 font-semibold text-white">
                      <AlertTriangle className="h-4 w-4 text-amber-400" />
                      <span className="font-mono text-blue-300">{inc.incident_code}</span>
                      <span>{inc.title}</span>
                    </div>
                    <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] uppercase text-amber-300">
                      {inc.severity} • {inc.risk_score}
                    </span>
                  </div>
                  <div className="mt-1.5 flex items-center gap-3 text-[11px] text-slate-400">
                    <span>Status: {inc.status}</span>
                    <span>•</span>
                    <span>Recommended: {inc.recommended_action || "Pending plan"}</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
          <h2 className="text-sm font-semibold text-white">Incident Dossier &amp; Timeline</h2>
          {!selected ? (
            <div className="mt-4 text-xs text-slate-400">Select an incident to review investigation history.</div>
          ) : (
            <div className="mt-4 space-y-4 text-xs">
              <div className="flex items-center gap-2 font-semibold text-white">
                <ShieldAlert className="h-4 w-4 text-red-400" />
                <span>{selected.incident_code}</span>
              </div>
              <div className="rounded-lg border border-sentinel-border bg-sentinel-bg/60 p-3 space-y-1">
                <div className="text-slate-400">Recommended Containment</div>
                <div className="font-mono text-blue-300">{selected.recommended_action || "None generated yet"}</div>
              </div>
              <div>
                <div className="mb-1 font-semibold text-slate-300">Investigation History</div>
                <div className="space-y-2">
                  {selected.investigation_history_json.map((step, idx) => (
                    <div key={idx} className="rounded border border-sentinel-border bg-sentinel-bg p-2.5 font-mono text-[11px] text-slate-300">
                      {JSON.stringify(step)}
                    </div>
                  ))}
                </div>
              </div>
              {canModify && selected.status !== "contained" && (
                <button
                  type="button"
                  onClick={() => void handleInvestigate(selected.id)}
                  className="w-full rounded-lg bg-amber-600 px-3 py-2 font-medium text-white hover:bg-amber-500"
                >
                  Investigate &amp; Propose Containment
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
