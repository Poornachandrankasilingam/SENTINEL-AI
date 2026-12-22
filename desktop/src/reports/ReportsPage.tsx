import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Download, FileBarChart2, FilePlus2 } from "lucide-react";
import type { SentinelApiClient } from "../lib/api";
import { ApiRequestError } from "../lib/api";
import type { ReportItem, User } from "../lib/types";

interface ReportsPageProps {
  api: SentinelApiClient;
  currentUser: User;
}

const REPORT_TYPES = [
  { value: "daily_security", label: "Daily Security Report" },
  { value: "weekly_security", label: "Weekly Security Report" },
  { value: "threat_summary", label: "Threat Summary Report" },
  { value: "vulnerability_report", label: "Vulnerability Report" },
  { value: "agent_performance", label: "Agent Performance Report" },
  { value: "application_health", label: "Application Health Report" }
];

export function ReportsPage({ api, currentUser }: ReportsPageProps) {
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [reportType, setReportType] = useState("daily_security");
  const [format, setFormat] = useState<"pdf" | "csv">("pdf");
  const [periodDays, setPeriodDays] = useState(7);
  const [customTitle, setCustomTitle] = useState("");
  const [generating, setGenerating] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const canGenerate = currentUser.role === "admin" || currentUser.role === "analyst";

  const loadReports = useCallback(async () => {
    try {
      setReports(await api.listReports());
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to load reports.");
    }
  }, [api]);

  useEffect(() => {
    void loadReports();
  }, [loadReports]);

  async function handleGenerate(e: FormEvent) {
    e.preventDefault();
    setGenerating(true);
    setError(null);
    setMessage(null);
    try {
      const created = await api.generateReport({
        report_type: reportType,
        format,
        period_days: periodDays,
        title: customTitle.trim() || undefined
      });
      setMessage(`Generated ${created.format.toUpperCase()} report '${created.title}'.`);
      setCustomTitle("");
      await loadReports();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Report generation failed.");
    } finally {
      setGenerating(false);
    }
  }

  async function handleDownload(report: ReportItem) {
    setError(null);
    try {
      const blob = await api.downloadReportBlob(report.id);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${report.report_type}-${report.id.slice(0, 8)}.${report.format}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to download report.");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Analytics &amp; Security Reports</h1>
        <p className="mt-1 text-xs text-slate-400">
          Generate executive PDF and structured CSV reports backed by Agent 05 intelligence correlation.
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

      {canGenerate && (
        <form onSubmit={handleGenerate} className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
          <div className="grid gap-3 sm:grid-cols-5">
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
              className="rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
            >
              {REPORT_TYPES.map((rt) => (
                <option key={rt.value} value={rt.value}>
                  {rt.label}
                </option>
              ))}
            </select>

            <select
              value={format}
              onChange={(e) => setFormat(e.target.value as "pdf" | "csv")}
              className="rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
            >
              <option value="pdf">PDF Document</option>
              <option value="csv">CSV Export</option>
            </select>

            <select
              value={periodDays}
              onChange={(e) => setPeriodDays(Number(e.target.value))}
              className="rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
            >
              <option value={1}>Last 24 Hours</option>
              <option value={7}>Last 7 Days</option>
              <option value={30}>Last 30 Days</option>
            </select>

            <input
              type="text"
              value={customTitle}
              onChange={(e) => setCustomTitle(e.target.value)}
              placeholder="Optional report title"
              className="rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
            />

            <button
              type="submit"
              disabled={generating}
              className="flex items-center justify-center gap-1.5 rounded-lg bg-blue-600 px-3 py-2 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-60"
            >
              <FilePlus2 className="h-3.5 w-3.5" />
              <span>{generating ? "Generating..." : "Generate Report"}</span>
            </button>
          </div>
        </form>
      )}

      <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <FileBarChart2 className="h-4 w-4 text-blue-400" />
          <span>Generated Reports ({reports.length})</span>
        </div>

        {reports.length === 0 ? (
          <div className="mt-4 rounded-lg border border-dashed border-sentinel-border bg-sentinel-bg/50 p-8 text-center text-xs text-slate-400">
            No reports generated yet.
          </div>
        ) : (
          <div className="mt-4 space-y-2.5">
            {reports.map((rep) => (
              <div
                key={rep.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-sentinel-border bg-sentinel-bg/60 p-4 text-xs"
              >
                <div>
                  <div className="font-semibold text-white">{rep.title}</div>
                  <div className="mt-0.5 font-mono text-[11px] text-slate-400">
                    {rep.report_type} • {rep.format.toUpperCase()} • {new Date(rep.created_at).toLocaleString()}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => void handleDownload(rep)}
                  className="flex items-center gap-1.5 rounded-lg border border-blue-500/30 bg-blue-500/10 px-3 py-1.5 text-xs font-medium text-blue-300 hover:bg-blue-500/20"
                >
                  <Download className="h-3.5 w-3.5" />
                  <span>Download {rep.format.toUpperCase()}</span>
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
