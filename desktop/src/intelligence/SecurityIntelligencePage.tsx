import { useCallback, useEffect, useState } from "react";
import { Radar, RefreshCw, ShieldCheck } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { SentinelApiClient } from "../lib/api";
import { ApiRequestError } from "../lib/api";
import type { IntelligenceSummary } from "../lib/types";

interface SecurityIntelligencePageProps {
  api: SentinelApiClient;
}

export function SecurityIntelligencePage({ api }: SecurityIntelligencePageProps) {
  const [periodDays, setPeriodDays] = useState(30);
  const [intel, setIntel] = useState<IntelligenceSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadIntel = useCallback(async () => {
    setError(null);
    try {
      setIntel(await api.intelligenceSummary(periodDays));
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to load security intelligence.");
    }
  }, [api, periodDays]);

  useEffect(() => {
    void loadIntel();
  }, [loadIntel]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">Security Intelligence &amp; Correlation</h1>
          <p className="mt-1 text-xs text-slate-400">
            Cross-incident correlation, recurring threat clustering, and risk trend analytics by Agent 05.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={periodDays}
            onChange={(e) => setPeriodDays(Number(e.target.value))}
            className="rounded-lg border border-sentinel-border bg-sentinel-panel px-3 py-1.5 text-xs text-slate-200"
          >
            <option value={7}>Last 7 Days</option>
            <option value={30}>Last 30 Days</option>
            <option value={90}>Last 90 Days</option>
          </select>
          <button
            type="button"
            onClick={() => void loadIntel()}
            className="flex items-center gap-1.5 rounded-lg border border-sentinel-border bg-sentinel-panel px-3 py-1.5 text-xs text-slate-200 hover:bg-sentinel-elevated"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-xs text-red-300">
          {error}
        </div>
      )}

      {intel && (
        <>
          <div className="rounded-xl border border-blue-500/30 bg-sentinel-panel p-5">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <Radar className="h-4 w-4 text-blue-400" />
              <span>Executive Security Summary</span>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-slate-300">{intel.executive_summary}</p>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
              <h2 className="text-sm font-semibold text-white">Risk Score Trend Analytics</h2>
              <div className="mt-4 h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={intel.risk_trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                    <XAxis dataKey="date" stroke="#94A3B8" fontSize={10} />
                    <YAxis domain={[0, 100]} stroke="#94A3B8" fontSize={11} />
                    <Tooltip contentStyle={{ backgroundColor: "#0B1120", borderColor: "#1E293B", fontSize: "12px" }} />
                    <Bar dataKey="avg_risk_score" fill="#3B82F6" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="max_risk_score" fill="#F59E0B" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
              <div className="flex items-center gap-2 text-sm font-semibold text-white">
                <ShieldCheck className="h-4 w-4 text-emerald-400" />
                <span>Prioritized Recommendations</span>
              </div>
              <ul className="mt-4 space-y-2.5 text-xs">
                {intel.recommendations.map((rec, i) => (
                  <li key={i} className="rounded-lg border border-sentinel-border bg-sentinel-bg/60 p-3 text-slate-200">
                    {rec}
                  </li>
                ))}
              </ul>
            </div>
          </div>

          <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
            <h2 className="text-sm font-semibold text-white">Recurring Threat Patterns</h2>
            {intel.recurring_patterns.length === 0 ? (
              <div className="mt-4 text-xs text-slate-400">No recurring threat patterns identified in this window.</div>
            ) : (
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-sentinel-border text-slate-400">
                    <tr>
                      <th className="pb-2">Rule ID</th>
                      <th className="pb-2">Threat Type</th>
                      <th className="pb-2">Occurrences</th>
                      <th className="pb-2">Avg / Max Risk</th>
                      <th className="pb-2">Affected Applications</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-sentinel-border">
                    {intel.recurring_patterns.map((p) => (
                      <tr key={`${p.threat_type}-${p.rule_id}`}>
                        <td className="py-2.5 font-mono text-blue-300">{p.rule_id}</td>
                        <td className="py-2.5">{p.threat_type}</td>
                        <td className="py-2.5 font-mono">{p.occurrences}</td>
                        <td className="py-2.5 font-mono">
                          {p.avg_risk_score} / {p.max_risk_score}
                        </td>
                        <td className="py-2.5 text-slate-300">{p.affected_applications.join(", ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
