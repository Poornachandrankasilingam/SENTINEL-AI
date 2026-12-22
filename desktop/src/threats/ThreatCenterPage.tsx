import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Search, ShieldAlert, Sparkles } from "lucide-react";
import type { SentinelApiClient } from "../lib/api";
import { ApiRequestError } from "../lib/api";
import type { Application, ThreatItem, User } from "../lib/types";

interface ThreatCenterPageProps {
  api: SentinelApiClient;
  currentUser: User;
}

const SEVERITY_BADGES: Record<string, string> = {
  critical: "border-red-500/40 bg-red-500/15 text-red-300",
  high: "border-orange-500/40 bg-orange-500/15 text-orange-300",
  medium: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  low: "border-blue-500/40 bg-blue-500/15 text-blue-300"
};

export function ThreatCenterPage({ api, currentUser }: ThreatCenterPageProps) {
  const [applications, setApplications] = useState<Application[]>([]);
  const [threats, setThreats] = useState<ThreatItem[]>([]);
  const [selectedThreat, setSelectedThreat] = useState<ThreatItem | null>(null);
  const [filterApp, setFilterApp] = useState("");
  const [filterSeverity, setFilterSeverity] = useState("");
  const [analyzeAppId, setAnalyzeAppId] = useState("");
  const [promptInput, setPromptInput] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const canAnalyze = currentUser.role === "admin" || currentUser.role === "analyst";

  const loadData = useCallback(async () => {
    setError(null);
    try {
      const [apps, rows] = await Promise.all([
        api.listApplications(),
        api.listThreats({
          application_id: filterApp || undefined,
          severity: filterSeverity || undefined
        })
      ]);
      setApplications(apps);
      setThreats(rows);
      if (apps.length > 0) {
        setAnalyzeAppId((prev) => prev || apps[0].id);
      }
      if (rows.length > 0) {
        setSelectedThreat((prev) => prev ?? rows[0]);
      }
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to load threats.");
    }
  }, [api, filterApp, filterSeverity]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleAnalyze(e: FormEvent) {
    e.preventDefault();
    if (!analyzeAppId) {
      setError("Select an application to run threat analysis.");
      return;
    }
    setError(null);
    setStatusMessage(null);
    try {
      const res = await api.analyzeThreats({
        application_id: analyzeAppId,
        prompt_text: promptInput
      });
      setStatusMessage(res.summary);
      if (res.threats.length > 0) {
        setSelectedThreat(res.threats[0]);
      }
      await loadData();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Threat analysis failed.");
    }
  }

  async function handleInvestigate(threatId: string) {
    setError(null);
    try {
      const updated = await api.investigateThreat(threatId);
      setSelectedThreat(updated);
      setStatusMessage(`Marked threat '${updated.threat_name}' as investigating.`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to update threat.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">Threat Detection Center</h1>
          <p className="mt-1 text-xs text-slate-400">
            Deterministic security rules paired with centralized risk scoring (R = 0.35S + 0.25I + 0.20C + 0.20E).
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={filterApp}
            onChange={(e) => setFilterApp(e.target.value)}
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
            value={filterSeverity}
            onChange={(e) => setFilterSeverity(e.target.value)}
            className="rounded-lg border border-sentinel-border bg-sentinel-panel px-3 py-1.5 text-xs text-slate-200"
          >
            <option value="">All Severities</option>
            <option value="critical">critical</option>
            <option value="high">high</option>
            <option value="medium">medium</option>
            <option value="low">low</option>
          </select>
        </div>
      </div>

      {statusMessage && (
        <div className="rounded-lg border border-blue-500/40 bg-blue-500/10 px-4 py-2.5 text-xs text-blue-200">
          {statusMessage}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-xs text-red-300">
          {error}
        </div>
      )}

      {canAnalyze && (
        <div className="grid gap-4 lg:grid-cols-4">
          <div className="glass-panel flex flex-col items-center justify-center rounded-xl border border-sentinel-crimson/30 p-4">
            <div className="relative flex h-32 w-32 items-center justify-center overflow-hidden rounded-full border border-sentinel-crimson/40">
              <div className="absolute inset-3 rounded-full border border-sentinel-crimson/25" />
              <div className="absolute inset-7 rounded-full border border-sentinel-crimson/20" />
              <div
                className="radar-sweep absolute inset-0"
                style={{ background: "conic-gradient(from 0deg, rgba(255,42,85,0.42), transparent 65deg)" }}
              />
              {threats.slice(0, 4).map((t, idx) => (
                <span
                  key={t.id}
                  className="pulse-dot absolute h-2.5 w-2.5 rounded-full bg-sentinel-crimson shadow-[0_0_10px_#ff2a55]"
                  style={{
                    top: `${24 + ((idx * 23) % 52)}%`,
                    left: `${24 + ((idx * 31) % 52)}%`
                  }}
                />
              ))}
              <span className="h-2 w-2 rounded-full bg-sentinel-cyan" />
            </div>
            <div className="mt-2 font-mono text-[10px] uppercase tracking-wider text-slate-400">
              Live Threat Radar • {threats.length} Active
            </div>
          </div>

          <form
            onSubmit={handleAnalyze}
            className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5 space-y-3 lg:col-span-3 flex flex-col justify-center"
          >
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <Sparkles className="h-4 w-4 text-sentinel-cyan" />
              <span>Analyze Request / Prompt with Agent 02</span>
            </div>
            <div className="grid gap-3 sm:grid-cols-4">
              <select
                value={analyzeAppId}
                onChange={(e) => setAnalyzeAppId(e.target.value)}
                className="rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
              >
                <option value="">Select application...</option>
                {applications.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </select>
              <input
                type="text"
                required
                value={promptInput}
                onChange={(e) => setPromptInput(e.target.value)}
                placeholder="Paste suspicious prompt or payload to evaluate against deterministic + AI threat rules..."
                className="sm:col-span-2 rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
              />
              <button
                type="submit"
                className="flex items-center justify-center gap-1.5 rounded-lg bg-gradient-to-r from-sentinel-blue to-sentinel-cyan px-3 py-2 font-display text-[11px] font-bold tracking-wider text-navy-950 hover:brightness-110"
              >
                <Search className="h-3.5 w-3.5" />
                <span>Analyze Payload</span>
              </button>
            </div>
          </form>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5 lg:col-span-2">
          <h2 className="text-sm font-semibold text-white">Detected Threats ({threats.length})</h2>
          {threats.length === 0 ? (
            <div className="mt-4 rounded-lg border border-dashed border-sentinel-border bg-sentinel-bg/50 p-8 text-center text-xs text-slate-400">
              No threats detected yet.
            </div>
          ) : (
            <div className="mt-4 space-y-2.5">
              {threats.map((t) => {
                const appName = applications.find((a) => a.id === t.application_id)?.name ?? t.application_id;
                const badge = SEVERITY_BADGES[t.severity] ?? SEVERITY_BADGES.low;
                const active = selectedThreat?.id === t.id;
                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setSelectedThreat(t)}
                    className={`w-full rounded-lg border p-3.5 text-left text-xs transition ${
                      active
                        ? "border-blue-500/60 bg-sentinel-elevated"
                        : "border-sentinel-border bg-sentinel-bg/60 hover:border-slate-700"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2 font-semibold text-white">
                        <ShieldAlert className="h-4 w-4 text-amber-400" />
                        <span>{t.threat_name}</span>
                      </div>
                      <div className="flex items-center gap-2 font-mono text-[11px]">
                        <span className="text-slate-300">Risk {t.risk_score}</span>
                        <span className={`rounded border px-2 py-0.5 uppercase ${badge}`}>{t.severity}</span>
                      </div>
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
                      <span>App: {appName}</span>
                      <span>Type: {t.threat_type}</span>
                      <span>Confidence: {t.confidence_score}%</span>
                      <span>Status: {t.status}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
          <h2 className="text-sm font-semibold text-white">Threat Evidence &amp; Risk Breakdown</h2>
          {!selectedThreat ? (
            <div className="mt-4 text-xs text-slate-400">Select a threat to inspect scoring factors and recommendations.</div>
          ) : (
            <div className="mt-4 space-y-4 text-xs">
              <div>
                <div className="font-semibold text-slate-100">{selectedThreat.threat_name}</div>
                <div className="mt-1 font-mono text-[11px] text-slate-400">
                  Detected {new Date(selectedThreat.detected_at).toLocaleString()}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2 rounded-lg border border-sentinel-border bg-sentinel-bg/60 p-3 font-mono text-[11px]">
                <div>Severity (S): {selectedThreat.severity_score}</div>
                <div>Impact (I): {selectedThreat.impact_score}</div>
                <div>Confidence (C): {selectedThreat.confidence_score}</div>
                <div>Exposure (E): {selectedThreat.exposure_score}</div>
                <div className="col-span-2 border-t border-sentinel-border pt-2 font-semibold text-blue-300">
                  Central Risk Score: {selectedThreat.risk_score} ({selectedThreat.severity.toUpperCase()})
                </div>
              </div>

              <div>
                <div className="mb-1 font-semibold text-slate-300">Evidence</div>
                <pre className="overflow-x-auto rounded-lg border border-sentinel-border bg-sentinel-bg p-3 font-mono text-[11px] text-slate-300">
                  {JSON.stringify(selectedThreat.evidence_json, null, 2)}
                </pre>
              </div>

              <div>
                <div className="mb-1 font-semibold text-slate-300">Recommended Mitigations</div>
                <ul className="space-y-1.5 text-slate-300">
                  {selectedThreat.recommendations_json.map((rec, i) => (
                    <li key={i} className="rounded border border-sentinel-border bg-sentinel-bg/50 px-3 py-2">
                      {rec}
                    </li>
                  ))}
                </ul>
              </div>

              {canAnalyze && selectedThreat.status === "detected" && (
                <button
                  type="button"
                  onClick={() => void handleInvestigate(selectedThreat.id)}
                  className="w-full rounded-lg bg-amber-600 px-3 py-2 font-medium text-white hover:bg-amber-500"
                >
                  Mark Under Investigation
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
