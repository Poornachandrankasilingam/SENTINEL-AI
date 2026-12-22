import {
  Activity,
  Bot,
  Cpu,
  Maximize2,
  Minimize2,
  Radio,
  ShieldAlert,
  X
} from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import {
  CORE_STATES,
  ORBITAL_AGENTS_META,
  type CameraPreset,
  type CoreStateKey,
  type LightingMood
} from "../lib/sentinelCoreState";
import type { DashboardOverview, MonitoringUsageResponse } from "../lib/types";

export interface RobotActivityEntry {
  id: string;
  timestamp: string;
  state: CoreStateKey;
  action: string;
  detail: string;
}

interface OverviewPageProps {
  data: DashboardOverview | null;
  usage?: MonitoringUsageResponse | null;
  loading: boolean;
  transmissionText: string;
  coreState: CoreStateKey;
  robotActivityLog: RobotActivityEntry[];
  selectedOrbitalAgentCode: string | null;
  autoRotate: boolean;
  headTrack: boolean;
  xrayMode: boolean;
  scanBeam: boolean;
  lightingMood: LightingMood;
  onCoreStateChange: (state: CoreStateKey) => void;
  onCameraPreset: (preset: CameraPreset) => void;
  onToggleAutoRotate: () => void;
  onToggleHeadTrack: () => void;
  onToggleXRay: () => void;
  onToggleScanBeam: () => void;
  onLightingMoodChange: (mood: LightingMood) => void;
  onCloseOrbitalAgent: () => void;
}

const ROBOT_ACTIVITY_DESC: Record<CoreStateKey, string> = {
  IDLE: "Standing by on neural pedestal • Passive telemetry watch",
  LISTENING: "Audio & command receptor active • Awaiting directive",
  THINKING: "Correlating multi-agent signals in LangGraph engine",
  SPEAKING: "Transmitting synthesized operational briefing",
  ANALYZING: "Inspecting prompt payloads & orbital agent telemetry",
  SCANNING: "Sweeping authorized endpoints with laser posture scan",
  THREAT_DETECTED: "Defense stance raised • Threat signal flagged",
  ALERT: "Critical incident alert posture • HITL review requested",
  SUCCESS: "Verification complete • Security posture stabilized"
};

export function OverviewPage({
  data,
  usage,
  loading,
  transmissionText,
  coreState,
  robotActivityLog,
  selectedOrbitalAgentCode,
  autoRotate,
  headTrack,
  xrayMode,
  scanBeam,
  lightingMood,
  onCoreStateChange,
  onCameraPreset,
  onToggleAutoRotate,
  onToggleHeadTrack,
  onToggleXRay,
  onToggleScanBeam,
  onLightingMoodChange,
  onCloseOrbitalAgent
}: OverviewPageProps) {
  const navigate = useNavigate();
  const [expandedChartsModal, setExpandedChartsModal] = useState(false);

  const metrics: DashboardOverview = data ?? {
    total_applications: 0,
    active_models: 0,
    total_monitored_requests: 0,
    detected_threats: 0,
    critical_incidents: 0,
    open_vulnerabilities: 0,
    pending_approvals: 0,
    average_latency_ms: 0,
    agent_status_summary: [],
    severity_distribution: { low: 0, medium: 0, high: 0, critical: 0 },
    recent_events: [],
    recent_incidents: [],
    demo_mode: false
  };

  const rawPenalty =
    metrics.critical_incidents * 18 +
    metrics.detected_threats * 4 +
    metrics.open_vulnerabilities * 3 +
    metrics.pending_approvals * 2;
  const securityScore = Math.max(0, Math.min(100, 100 - rawPenalty));
  const ringCircumference = 163.36;
  const ringOffset = ringCircumference * (1 - securityScore / 100);

  const selectedAgentDb = selectedOrbitalAgentCode
    ? metrics.agent_status_summary.find((a) => a.code === selectedOrbitalAgentCode)
    : undefined;
  const selectedAgentMeta = selectedOrbitalAgentCode
    ? ORBITAL_AGENTS_META.find((m) => m.code === selectedOrbitalAgentCode)
    : undefined;

  const stateCfg = CORE_STATES[coreState];

  const severityData = [
    { name: "Low", count: metrics.severity_distribution.low },
    { name: "Medium", count: metrics.severity_distribution.medium },
    { name: "High", count: metrics.severity_distribution.high },
    { name: "Critical", count: metrics.severity_distribution.critical }
  ];

  // Combine live robot state log with real backend events/incidents for the Robot Activity Feed
  const combinedRobotFeed: RobotActivityEntry[] = [
    ...robotActivityLog,
    ...metrics.recent_incidents.slice(0, 3).map((inc) => ({
      id: `inc-${inc.id}`,
      timestamp: new Date(inc.created_at).toLocaleTimeString(),
      state: (inc.severity === "critical" ? "THREAT_DETECTED" : "ANALYZING") as CoreStateKey,
      action: `Incident ${inc.incident_code}`,
      detail: `${inc.title} (Risk ${inc.risk_score})`
    })),
    ...metrics.recent_events.slice(0, 3).map((ev) => ({
      id: `ev-${ev.id}`,
      timestamp: new Date(ev.timestamp).toLocaleTimeString(),
      state: (ev.status === "error" ? "ALERT" : "SCANNING") as CoreStateKey,
      action: `Telemetry ${ev.provider}/${ev.model_name}`,
      detail: `${ev.latency_ms} ms • ${ev.total_tokens} tokens (${ev.status})`
    }))
  ].slice(0, 8);

  return (
    <div className="flex h-full min-h-0 flex-1 overflow-hidden">
      {/* CENTER OPEN STAGE FOR 3D ROBOT (No heavy dashboard cards covering the robot) */}
      <section className="relative flex min-w-0 flex-1 flex-col justify-between p-4 pointer-events-none">
        {/* Top Floating Transmission & Orbital Node Inspector */}
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="glass-panel pointer-events-auto max-w-md rounded-2xl border border-sentinel-cyan/30 px-4 py-2.5">
            <div className="mb-1 flex items-center gap-2">
              <span className="pulse-dot h-2 w-2 rounded-full bg-sentinel-cyan" />
              <span className="font-mono text-[10px] uppercase tracking-widest text-sentinel-cyan">
                SENTINEL TRANSMISSION
              </span>
            </div>
            <h1 className="glow-text font-display text-sm font-bold tracking-[0.14em] text-white">
              Security Overview Dashboard
            </h1>
            <p className="mt-1 text-xs leading-relaxed text-slate-200">{transmissionText}</p>
          </div>

          {selectedAgentMeta && (
            <div className="glass-panel-strong pointer-events-auto w-72 rounded-2xl border border-sentinel-cyan/45 p-3.5">
              <div className="mb-1.5 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span
                    className="h-2.5 w-2.5 rounded-full"
                    style={{ backgroundColor: selectedAgentMeta.color }}
                  />
                  <span className="font-display text-xs tracking-wider text-white">
                    {selectedAgentDb?.name ?? selectedAgentMeta.short}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={onCloseOrbitalAgent}
                  className="text-slate-400 hover:text-white"
                  aria-label="Close agent popup"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
              <p className="mb-2 text-[11px] leading-relaxed text-slate-300">{selectedAgentMeta.description}</p>
              <div className="flex items-center justify-between border-t border-white/10 pt-2 font-mono text-[10px]">
                <span className="text-sentinel-emerald">
                  {selectedAgentDb?.is_enabled ? "ACTIVE" : "DISABLED"} • {selectedAgentDb?.total_runs ?? 0} RUNS
                </span>
                <button
                  type="button"
                  onClick={() => navigate(selectedAgentMeta.route)}
                  className="text-sentinel-cyan hover:underline"
                >
                  Open Module →
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Center Open Space — 3D Robot stands completely unobstructed here */}
        <div className="flex-1" />

        {/* Bottom 3D Core State Pills & Camera Inspection Toolbar */}
        <div className="pointer-events-auto flex flex-col items-center gap-2">
          <div className="font-mono text-[10px] uppercase tracking-widest text-slate-400">
            Drag to orbit 3D robot • Click orbital spheres to inspect agents
          </div>

          <div className="glass-panel flex flex-wrap justify-center gap-1.5 rounded-2xl border border-sentinel-cyan/25 px-3 py-2">
            {(Object.keys(CORE_STATES) as CoreStateKey[]).map((key) => {
              const cfg = CORE_STATES[key];
              const active = coreState === key;
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => onCoreStateChange(key)}
                  style={
                    active
                      ? { borderColor: cfg.hex, color: cfg.hex, backgroundColor: "rgba(255,255,255,0.08)" }
                      : undefined
                  }
                  className="rounded-full border border-white/15 px-2.5 py-1 font-mono text-[10px] tracking-wider text-slate-400 transition hover:text-white"
                >
                  {key}
                </button>
              );
            })}
          </div>

          <div className="glass-panel flex flex-wrap items-center justify-center gap-1.5 rounded-2xl border border-sentinel-cyan/25 px-3 py-1.5 font-mono text-[10px]">
            <span className="mr-1 hidden text-slate-500 sm:inline">CAM:</span>
            {(["full", "closeup", "side", "top", "reset"] as CameraPreset[]).map((preset) => (
              <button
                key={preset}
                type="button"
                onClick={() => onCameraPreset(preset)}
                className="rounded border border-white/10 px-2 py-0.5 capitalize text-slate-300 transition hover:border-sentinel-cyan/60 hover:text-sentinel-cyan"
              >
                {preset === "closeup" ? "Close-Up" : preset}
              </button>
            ))}
            <span className="mx-0.5 h-3.5 w-px bg-white/15" />
            <button
              type="button"
              onClick={onToggleAutoRotate}
              className={`rounded border px-2 py-0.5 transition ${
                autoRotate
                  ? "border-sentinel-cyan/60 bg-sentinel-cyan/10 text-sentinel-cyan"
                  : "border-white/10 text-slate-300 hover:border-sentinel-cyan/60"
              }`}
            >
              Auto-Rot
            </button>
            <button
              type="button"
              onClick={onToggleHeadTrack}
              className={`rounded border px-2 py-0.5 transition ${
                headTrack
                  ? "border-sentinel-cyan/60 bg-sentinel-cyan/10 text-sentinel-cyan"
                  : "border-white/10 text-slate-300 hover:border-sentinel-cyan/60"
              }`}
            >
              {headTrack ? "Track: ON" : "Track: OFF"}
            </button>
            <button
              type="button"
              onClick={onToggleXRay}
              className={`rounded border px-2 py-0.5 transition ${
                xrayMode
                  ? "border-sentinel-cyan/60 bg-sentinel-cyan/10 text-sentinel-cyan"
                  : "border-white/10 text-slate-300 hover:border-sentinel-cyan/60"
              }`}
            >
              X-Ray
            </button>
            <button
              type="button"
              onClick={onToggleScanBeam}
              className={`rounded border px-2 py-0.5 transition ${
                scanBeam
                  ? "border-sentinel-cyan/60 bg-sentinel-cyan/10 text-sentinel-cyan"
                  : "border-white/10 text-slate-300 hover:border-sentinel-cyan/60"
              }`}
            >
              Laser
            </button>
            <select
              value={lightingMood}
              onChange={(e) => onLightingMoodChange(e.target.value as LightingMood)}
              className="rounded border border-white/15 bg-navy-900 px-1.5 py-0.5 text-[10px] text-slate-200 focus:border-sentinel-cyan focus:outline-none"
            >
              <option value="cyber">Cyber Cyan</option>
              <option value="stealth">Stealth Dark</option>
              <option value="threat">Threat Red</option>
              <option value="silver">Studio Silver</option>
            </select>
          </div>
        </div>
      </section>

      {/* RIGHT SIDE TELEMETRY & ROBOT ACTIVITY PANEL */}
      <aside className="glass-panel pointer-events-auto flex w-80 xl:w-96 shrink-0 flex-col gap-3 overflow-y-auto border-y-0 border-r-0 border-l border-sentinel-cyan/20 p-3.5">
        {/* 1. LIVE ROBOT ACTIVITY STATUS CARD */}
        <div className="rounded-xl border border-sentinel-cyan/30 bg-navy-900/75 p-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Radio className="h-3.5 w-3.5 text-sentinel-cyan" />
              <span className="font-display text-[11px] font-bold tracking-wider text-white">ROBOT ACTIVITY</span>
            </div>
            <span
              className="rounded-full border px-2 py-0.5 font-mono text-[10px] font-bold tracking-wider"
              style={{ borderColor: stateCfg.hex, color: stateCfg.hex, backgroundColor: "rgba(255,255,255,0.05)" }}
            >
              {coreState}
            </span>
          </div>

          <p className="mt-1.5 text-[11px] leading-relaxed text-slate-300">{ROBOT_ACTIVITY_DESC[coreState]}</p>

          <div className="mt-2.5 grid grid-cols-2 gap-1.5 font-mono text-[10px]">
            <div className="rounded border border-white/10 bg-navy-950/60 px-2 py-1 text-slate-300">
              TRACKING: <span className="text-sentinel-cyan">{headTrack ? "ACTIVE" : "LOCKED"}</span>
            </div>
            <div className="rounded border border-white/10 bg-navy-950/60 px-2 py-1 text-slate-300">
              LASER: <span className="text-sentinel-emerald">{scanBeam || coreState === "SCANNING" ? "SWEEPING" : "STANDBY"}</span>
            </div>
            <div className="rounded border border-white/10 bg-navy-950/60 px-2 py-1 text-slate-300">
              ARMOR: <span className="text-sentinel-blue">{xrayMode ? "X-RAY" : "SEALED"}</span>
            </div>
            <div className="rounded border border-white/10 bg-navy-950/60 px-2 py-1 text-slate-300">
              ORBIT: <span className="text-sentinel-violet">{autoRotate ? "AUTO" : "MANUAL"}</span>
            </div>
          </div>
        </div>

        {/* 2. ROBOT & AGENT ACTIVITY STREAM */}
        <div className="rounded-xl border border-sentinel-cyan/20 bg-navy-900/65 p-3">
          <div className="mb-2 flex items-center justify-between">
            <div className="flex items-center gap-1.5 font-mono text-[10px] tracking-wider text-slate-300">
              <Activity className="h-3 w-3 text-sentinel-cyan" />
              <span>LIVE ACTIVITY TIMELINE</span>
            </div>
            {loading && <span className="font-mono text-[9px] text-sentinel-cyan">SYNCING...</span>}
          </div>

          <div className="max-h-44 space-y-1.5 overflow-y-auto pr-0.5">
            {combinedRobotFeed.length === 0 ? (
              <div className="rounded-lg border border-dashed border-white/10 p-3 text-center text-[11px] text-slate-400">
                Robot idle — awaiting telemetry or commands.
              </div>
            ) : (
              combinedRobotFeed.map((entry) => {
                const entryColor = CORE_STATES[entry.state]?.hex ?? "#00f0ff";
                return (
                  <div
                    key={entry.id}
                    className="rounded-lg border border-white/10 bg-navy-950/60 px-2.5 py-1.5 text-[11px]"
                  >
                    <div className="flex items-center justify-between font-mono text-[9px]">
                      <span style={{ color: entryColor }}>{entry.action}</span>
                      <span className="text-slate-500">{entry.timestamp}</span>
                    </div>
                    <div className="mt-0.5 truncate text-slate-300">{entry.detail}</div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* 3. SECURITY SCORE + REAL KPI STRIP */}
        <div className="rounded-xl border border-sentinel-cyan/20 bg-navy-900/65 p-3">
          <div className="flex items-center gap-3">
            <div className="relative h-14 w-14 shrink-0">
              <svg className="h-14 w-14 -rotate-90" viewBox="0 0 64 64">
                <circle cx="32" cy="32" r="26" stroke="rgba(255,255,255,0.08)" strokeWidth="5" fill="none" />
                <circle
                  cx="32"
                  cy="32"
                  r="26"
                  stroke={securityScore >= 75 ? "#00f0ff" : securityScore >= 45 ? "#ff9900" : "#ff2a55"}
                  strokeWidth="5"
                  fill="none"
                  strokeLinecap="round"
                  strokeDasharray={ringCircumference}
                  strokeDashoffset={ringOffset}
                />
              </svg>
              <div className="absolute inset-0 flex items-center justify-center font-display text-xs font-bold text-white">
                {securityScore}
              </div>
            </div>
            <div className="min-w-0 flex-1">
              <div className="font-mono text-[10px] text-slate-400">SECURITY POSTURE</div>
              <div
                className={`text-xs font-semibold ${
                  securityScore >= 75
                    ? "text-sentinel-emerald"
                    : securityScore >= 45
                      ? "text-sentinel-amber"
                      : "text-sentinel-crimson"
                }`}
              >
                {securityScore >= 75 ? "Strong" : securityScore >= 45 ? "Elevated Risk" : "Critical Alert"}
              </div>
              <div className="font-mono text-[10px] text-slate-400">
                Avg Latency: {metrics.average_latency_ms} ms
              </div>
            </div>
            <button
              type="button"
              onClick={() => setExpandedChartsModal(true)}
              title="Expand analytics charts"
              className="rounded-lg border border-sentinel-cyan/30 bg-navy-950/70 p-1.5 text-sentinel-cyan hover:bg-sentinel-cyan/10"
            >
              <Maximize2 className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="mt-3 grid grid-cols-3 gap-1.5 text-center">
            <div className="rounded-lg border border-white/10 bg-navy-950/60 p-1.5">
              <div className="font-mono text-[9px] text-slate-400">APPS</div>
              <div className="font-display text-sm font-bold text-sentinel-cyan">{metrics.total_applications}</div>
            </div>
            <div className="rounded-lg border border-white/10 bg-navy-950/60 p-1.5">
              <div className="font-mono text-[9px] text-slate-400">THREATS</div>
              <div className="font-display text-sm font-bold text-sentinel-amber">{metrics.detected_threats}</div>
            </div>
            <div className="rounded-lg border border-white/10 bg-navy-950/60 p-1.5">
              <div className="font-mono text-[9px] text-slate-400">CRITICAL</div>
              <div className="font-display text-sm font-bold text-sentinel-crimson">{metrics.critical_incidents}</div>
            </div>
            <div className="rounded-lg border border-white/10 bg-navy-950/60 p-1.5">
              <div className="font-mono text-[9px] text-slate-400">MODELS</div>
              <div className="font-display text-sm font-bold text-sentinel-blue">{metrics.active_models}</div>
            </div>
            <div className="rounded-lg border border-white/10 bg-navy-950/60 p-1.5">
              <div className="font-mono text-[9px] text-slate-400">REQUESTS</div>
              <div className="font-display text-sm font-bold text-sentinel-emerald">{metrics.total_monitored_requests}</div>
            </div>
            <div className="rounded-lg border border-white/10 bg-navy-950/60 p-1.5">
              <div className="font-mono text-[9px] text-slate-400">APPROVALS</div>
              <div className="font-display text-sm font-bold text-sentinel-violet">{metrics.pending_approvals}</div>
            </div>
          </div>
        </div>

        {/* 4. FIVE-AGENT ORCHESTRATION READINESS */}
        <div className="rounded-xl border border-sentinel-cyan/20 bg-navy-900/65 p-3">
          <div className="mb-2 flex items-center justify-between">
            <span className="font-mono text-[10px] font-semibold tracking-wider text-slate-300">
              Five-Agent Orchestration Readiness
            </span>
            <button
              type="button"
              onClick={() => navigate("/agents")}
              className="font-mono text-[10px] text-sentinel-cyan hover:underline"
            >
              Manage
            </button>
          </div>
          <div className="space-y-1.5">
            {metrics.agent_status_summary.length === 0 ? (
              <div className="py-3 text-center text-[11px] text-slate-400">No agents registered.</div>
            ) : (
              metrics.agent_status_summary.map((agent, idx) => {
                const meta = ORBITAL_AGENTS_META.find((m) => m.code === agent.code) ?? ORBITAL_AGENTS_META[idx];
                return (
                  <div
                    key={agent.id}
                    onClick={() => navigate("/agents")}
                    className="flex cursor-pointer items-center justify-between rounded-lg border border-white/10 bg-navy-950/60 px-2.5 py-1.5 text-[11px] transition hover:border-sentinel-cyan/40"
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <Bot className="h-3.5 w-3.5 shrink-0" style={{ color: meta?.color ?? "#00f0ff" }} />
                      <span className="truncate font-medium text-slate-100">{agent.name}</span>
                    </div>
                    <div className="flex shrink-0 items-center gap-2 font-mono text-[9px]">
                      <span className="text-slate-400">{agent.total_runs}r</span>
                      <span className={agent.is_enabled ? "text-sentinel-emerald" : "text-slate-500"}>
                        {agent.is_enabled ? agent.status.toUpperCase() : "OFF"}
                      </span>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* 5. MINI TELEMETRY SPARKLINE */}
        <div className="rounded-xl border border-sentinel-cyan/20 bg-navy-900/65 p-3">
          <div className="mb-1.5 flex items-center justify-between">
            <div className="flex items-center gap-1.5 font-mono text-[10px] text-slate-300">
              <Cpu className="h-3 w-3 text-sentinel-blue" />
              <span>TRAFFIC WAVEFORM (24H)</span>
            </div>
            <button
              type="button"
              onClick={() => setExpandedChartsModal(true)}
              className="font-mono text-[10px] text-sentinel-cyan hover:underline"
            >
              Charts
            </button>
          </div>
          <div className="h-24">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={usage?.series ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#163257" />
                <XAxis dataKey="bucket" hide />
                <YAxis hide allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#050c1d",
                    borderColor: "rgba(0, 240, 255, 0.3)",
                    borderRadius: "8px",
                    fontSize: "10px"
                  }}
                />
                <Area type="monotone" dataKey="request_count" stroke="#00f0ff" fill="#00f0ff" fillOpacity={0.2} />
                <Area type="monotone" dataKey="error_count" stroke="#ff2a55" fill="#ff2a55" fillOpacity={0.2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* 6. RECENT INCIDENTS MINI-LIST */}
        <div className="rounded-xl border border-sentinel-cyan/20 bg-navy-900/65 p-3">
          <div className="mb-2 flex items-center justify-between">
            <div className="flex items-center gap-1.5 font-mono text-[10px] text-slate-300">
              <ShieldAlert className="h-3 w-3 text-sentinel-crimson" />
              <span>RECENT INCIDENTS</span>
            </div>
            <button
              type="button"
              onClick={() => navigate("/incidents")}
              className="font-mono text-[10px] text-sentinel-cyan hover:underline"
            >
              View All
            </button>
          </div>
          {metrics.recent_incidents.length === 0 ? (
            <div className="rounded-lg border border-dashed border-white/10 p-3 text-center text-[11px] text-slate-400">
              No active incidents recorded.
            </div>
          ) : (
            <div className="space-y-1.5">
              {metrics.recent_incidents.slice(0, 4).map((inc) => (
                <div
                  key={inc.id}
                  onClick={() => navigate("/incidents")}
                  className="cursor-pointer rounded-lg border border-white/10 bg-navy-950/60 px-2.5 py-2 text-[11px] transition hover:border-sentinel-cyan/40"
                >
                  <div className="flex items-center justify-between font-mono text-[9px]">
                    <span className="text-sentinel-amber">{inc.incident_code}</span>
                    <span className="uppercase text-sentinel-crimson">{inc.severity}</span>
                  </div>
                  <div className="mt-0.5 truncate font-medium text-slate-100">{inc.title}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </aside>

      {/* EXPANDED CHARTS MODAL (on demand so center robot stays clear by default) */}
      {expandedChartsModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 pointer-events-auto">
          <div className="glass-panel-strong w-full max-w-4xl rounded-2xl border border-sentinel-cyan/35 p-6 space-y-5">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-sm font-bold tracking-wider text-white">
                Expanded Telemetry &amp; Severity Analytics
              </h2>
              <button
                type="button"
                onClick={() => setExpandedChartsModal(false)}
                className="flex items-center gap-1 rounded-lg border border-white/15 px-2.5 py-1 text-xs text-slate-300 hover:text-white"
              >
                <Minimize2 className="h-3.5 w-3.5" />
                <span>Close</span>
              </button>
            </div>
            <div className="grid gap-4 md:grid-cols-2">
              <div className="rounded-xl border border-white/10 bg-navy-900/70 p-4">
                <div className="mb-2 font-mono text-xs text-sentinel-cyan">Request Traffic &amp; Errors (24h)</div>
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={usage?.series ?? []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#163257" />
                      <XAxis dataKey="bucket" stroke="#94A3B8" fontSize={10} />
                      <YAxis allowDecimals={false} stroke="#94A3B8" fontSize={10} />
                      <Tooltip contentStyle={{ backgroundColor: "#050c1d", borderColor: "#00f0ff", fontSize: "11px" }} />
                      <Area type="monotone" dataKey="request_count" stroke="#00f0ff" fill="#00f0ff" fillOpacity={0.2} />
                      <Area type="monotone" dataKey="error_count" stroke="#ff2a55" fill="#ff2a55" fillOpacity={0.2} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>
              <div className="rounded-xl border border-white/10 bg-navy-900/70 p-4">
                <div className="mb-2 font-mono text-xs text-sentinel-blue">Threat Severity Distribution</div>
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={severityData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#163257" />
                      <XAxis dataKey="name" stroke="#94A3B8" fontSize={10} />
                      <YAxis allowDecimals={false} stroke="#94A3B8" fontSize={10} />
                      <Tooltip contentStyle={{ backgroundColor: "#050c1d", borderColor: "#00f0ff", fontSize: "11px" }} />
                      <Bar dataKey="count" fill="#1a8cff" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
