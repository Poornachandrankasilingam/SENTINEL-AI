import { useCallback, useEffect, useState, type FormEvent } from "react";
import { CheckCircle2, Play, ShieldCheck } from "lucide-react";
import type { SentinelApiClient } from "../lib/api";
import { ApiRequestError } from "../lib/api";
import type { Application, AuditRunItem, User, VulnerabilityItem } from "../lib/types";

interface SecurityAuditPageProps {
  api: SentinelApiClient;
  currentUser: User;
}

export function SecurityAuditPage({ api, currentUser }: SecurityAuditPageProps) {
  const [applications, setApplications] = useState<Application[]>([]);
  const [audits, setAudits] = useState<AuditRunItem[]>([]);
  const [vulns, setVulns] = useState<VulnerabilityItem[]>([]);
  const [selectedAppId, setSelectedAppId] = useState("");
  const [scanProfile, setScanProfile] = useState<"standard" | "deep" | "dependency">("standard");
  const [running, setRunning] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const canAudit = currentUser.role === "admin" || currentUser.role === "analyst";

  const loadData = useCallback(async () => {
    try {
      const [apps, runs, findings] = await Promise.all([
        api.listApplications(),
        api.listAudits(),
        api.listVulnerabilities()
      ]);
      setApplications(apps);
      setAudits(runs);
      setVulns(findings);
      if (apps.length > 0) {
        setSelectedAppId((prev) => prev || apps[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to load audit center.");
    }
  }, [api]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleStartAudit(e: FormEvent) {
    e.preventDefault();
    if (!selectedAppId) {
      setError("Register and select an authorized AI application first.");
      return;
    }
    setRunning(true);
    setError(null);
    setMessage(null);
    try {
      const res = await api.startAudit(selectedAppId, scanProfile);
      setMessage(
        `Completed '${scanProfile}' audit run (${res.findings.length} findings discovered).`
      );
      await loadData();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Security audit failed.");
    } finally {
      setRunning(false);
    }
  }

  async function handleStatusChange(
    vulnId: string,
    nextStatus: "acknowledged" | "in_progress" | "resolved" | "false_positive"
  ) {
    setError(null);
    try {
      await api.updateVulnerability(vulnId, nextStatus);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to update finding.");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Security Audit Center</h1>
        <p className="mt-1 text-xs text-slate-400">
          Authorized configuration, authentication, privacy, guardrail, and dependency posture audits powered by Agent 03.
        </p>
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

      {canAudit && (
        <form onSubmit={handleStartAudit} className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
          <div className="flex flex-wrap items-center gap-3">
            <select
              value={selectedAppId}
              onChange={(e) => setSelectedAppId(e.target.value)}
              className="min-w-[220px] rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
            >
              <option value="">Select authorized application...</option>
              {applications.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} {a.is_authorized_for_audit ? "" : "(Audit Unauthorized)"}
                </option>
              ))}
            </select>

            <select
              value={scanProfile}
              onChange={(e) => setScanProfile(e.target.value as "standard" | "deep" | "dependency")}
              className="rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
            >
              <option value="standard">Standard Posture &amp; Guardrail Scan</option>
              <option value="dependency">Dependency CVE Audit (pip-audit)</option>
              <option value="deep">Deep Audit (Posture + Bandit + pip-audit)</option>
            </select>

            <button
              type="submit"
              disabled={running}
              className="flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-60"
            >
              <Play className="h-3.5 w-3.5" />
              <span>{running ? "Auditing..." : "Start Authorized Audit"}</span>
            </button>
          </div>
        </form>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
          <h2 className="text-sm font-semibold text-white">Scan History ({audits.length})</h2>
          <div className="mt-4 space-y-2.5 text-xs">
            {audits.length === 0 ? (
              <div className="rounded-lg border border-dashed border-sentinel-border bg-sentinel-bg/50 p-4 text-slate-400">
                No audits executed yet.
              </div>
            ) : (
              audits.map((run) => {
                const appName = applications.find((a) => a.id === run.application_id)?.name ?? run.application_id;
                return (
                  <div key={run.id} className="rounded-lg border border-sentinel-border bg-sentinel-bg/60 p-3">
                    <div className="flex items-center justify-between font-medium text-white">
                      <span>{appName}</span>
                      <span className="font-mono text-[11px] text-blue-300">{run.findings_count} findings</span>
                    </div>
                    <div className="mt-1 flex items-center justify-between font-mono text-[11px] text-slate-400">
                      <span>Profile: {run.scan_profile}</span>
                      <span>{new Date(run.started_at).toLocaleString()}</span>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5 lg:col-span-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <ShieldCheck className="h-4 w-4 text-blue-400" />
            <span>Vulnerability Findings ({vulns.length})</span>
          </div>

          {vulns.length === 0 ? (
            <div className="mt-4 rounded-lg border border-dashed border-sentinel-border bg-sentinel-bg/50 p-8 text-center text-xs text-slate-400">
              No vulnerability findings recorded.
            </div>
          ) : (
            <div className="mt-4 space-y-3">
              {vulns.map((v) => (
                <div key={v.id} className="rounded-lg border border-sentinel-border bg-sentinel-bg/60 p-4 text-xs space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-semibold text-white">
                      <span className="mr-2 font-mono text-slate-400">[{v.rule_id}]</span>
                      {v.title}
                    </div>
                    <div className="flex items-center gap-2 font-mono text-[11px]">
                      <span className="rounded bg-slate-800 px-2 py-0.5 uppercase text-amber-300">{v.severity}</span>
                      <span className="rounded border border-sentinel-border px-2 py-0.5 uppercase text-slate-300">
                        {v.status}
                      </span>
                    </div>
                  </div>
                  <p className="text-slate-300">{v.description}</p>
                  <div className="rounded border border-emerald-500/20 bg-emerald-500/5 px-3 py-2 text-emerald-200">
                    <span className="font-semibold">Remediation: </span>
                    {v.remediation}
                  </div>
                  {canAudit && v.status !== "resolved" && (
                    <div className="flex flex-wrap gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() => void handleStatusChange(v.id, "in_progress")}
                        className="rounded border border-sentinel-border bg-sentinel-panel px-2.5 py-1 text-[11px] text-slate-200 hover:bg-sentinel-elevated"
                      >
                        Mark In Progress
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleStatusChange(v.id, "resolved")}
                        className="flex items-center gap-1 rounded border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-[11px] text-emerald-300 hover:bg-emerald-500/20"
                      >
                        <CheckCircle2 className="h-3 w-3" />
                        <span>Resolve</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleStatusChange(v.id, "false_positive")}
                        className="rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] text-slate-300 hover:bg-slate-700"
                      >
                        False Positive
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
