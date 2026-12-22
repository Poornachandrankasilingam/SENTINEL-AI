import { useEffect, useState } from "react";
import { LogOut, RefreshCw, ShieldCheck, Wifi, WifiOff } from "lucide-react";
import { CORE_STATES, type CoreStateKey } from "../lib/sentinelCoreState";
import type { BackendConnection, User } from "../lib/types";

interface TopBarProps {
  user: User;
  connection: BackendConnection;
  wsConnected: boolean;
  demoMode: boolean;
  coreState: CoreStateKey;
  agentsOnline: number;
  onRefresh: () => void;
  onSignOut: () => void;
}

export function TopBar({
  user,
  connection,
  wsConnected,
  demoMode,
  coreState,
  agentsOnline,
  onRefresh,
  onSignOut
}: TopBarProps) {
  const [clockText, setClockText] = useState(() => new Date().toTimeString().split(" ")[0]);
  const isHealthy = connection.status === "healthy";
  const stateCfg = CORE_STATES[coreState];

  useEffect(() => {
    const id = window.setInterval(() => {
      setClockText(new Date().toTimeString().split(" ")[0]);
    }, 1000);
    return () => window.clearInterval(id);
  }, []);

  return (
    <header className="glass-panel pointer-events-auto flex h-14 shrink-0 items-center justify-between border-x-0 border-t-0 border-b border-sentinel-cyan/20 px-4">
      <div className="flex items-center gap-3">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-sentinel-cyan/50 bg-sentinel-cyan/10 text-sentinel-cyan">
          <svg className="h-5 w-5" viewBox="0 0 64 64" fill="none">
            <polygon points="32,4 56,18 56,46 32,60 8,46 8,18" stroke="currentColor" strokeWidth="3.5" />
            <circle cx="32" cy="32" r="8" fill="currentColor" />
          </svg>
        </div>

        <div>
          <div className="flex items-center gap-2">
            <span className="font-display text-sm font-bold tracking-[0.2em] text-white">SENTINEL AI</span>
            {demoMode && (
              <span className="rounded border border-sentinel-amber/40 bg-sentinel-amber/15 px-2 py-0.5 font-mono text-[10px] font-semibold tracking-wider text-sentinel-amber">
                DEMO MODE
              </span>
            )}
          </div>
          <p className="hidden font-mono text-[10px] tracking-wider text-slate-400 sm:block">
            127.0.0.1:{connection.port} • SIDECAR {connection.status.toUpperCase()}
          </p>
        </div>
      </div>

      {/* Center Live Core State Chip */}
      <div className="hidden items-center gap-2.5 rounded-full border border-sentinel-cyan/30 bg-navy-900/60 px-3.5 py-1 md:flex">
        <span
          className="pulse-dot h-2.5 w-2.5 rounded-full"
          style={{ backgroundColor: stateCfg.hex }}
        />
        <span className="font-mono text-[10px] text-slate-400">CORE STATE:</span>
        <span className="font-mono text-xs font-bold tracking-widest" style={{ color: stateCfg.hex }}>
          {stateCfg.label}
        </span>
      </div>

      <div className="flex items-center gap-2.5">
        <div
          className={`hidden items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[10px] lg:flex ${
            isHealthy
              ? "border-sentinel-emerald/30 bg-sentinel-emerald/10 text-sentinel-emerald"
              : "border-sentinel-amber/30 bg-sentinel-amber/10 text-sentinel-amber"
          }`}
        >
          <span className={`pulse-dot h-1.5 w-1.5 rounded-full ${isHealthy ? "bg-sentinel-emerald" : "bg-sentinel-amber"}`} />
          <span>{agentsOnline} AGENTS ONLINE</span>
        </div>

        <div
          className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[10px] ${
            wsConnected
              ? "border-sentinel-cyan/35 bg-sentinel-cyan/10 text-sentinel-cyan"
              : "border-slate-700 bg-navy-900/70 text-slate-400"
          }`}
        >
          {wsConnected ? <Wifi className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}
          <span className="hidden sm:inline">{wsConnected ? "LIVE" : "OFFLINE"}</span>
        </div>

        <div className="hidden font-mono text-xs tracking-wider text-slate-300 xl:block">{clockText}</div>

        <button
          type="button"
          onClick={onRefresh}
          title="Refresh telemetry"
          className="flex items-center gap-1 rounded-lg border border-sentinel-cyan/25 bg-navy-900/70 px-2.5 py-1.5 text-xs text-slate-300 transition hover:border-sentinel-cyan/60 hover:text-white"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Sync</span>
        </button>

        <div className="hidden items-center gap-1.5 rounded-lg border border-white/10 bg-navy-900/70 px-2.5 py-1 text-xs md:flex">
          <ShieldCheck className="h-3.5 w-3.5 text-sentinel-cyan" />
          <span className="font-medium text-slate-200">{user.full_name}</span>
          <span className="rounded bg-sentinel-cyan/15 px-1.5 py-0.5 font-mono text-[10px] uppercase text-sentinel-cyan">
            {user.role}
          </span>
        </div>

        <button
          type="button"
          onClick={onSignOut}
          title="Sign out"
          className="flex items-center gap-1 rounded-lg border border-white/10 bg-navy-900/70 px-2.5 py-1.5 text-xs text-slate-300 transition hover:border-sentinel-crimson/50 hover:bg-sentinel-crimson/10 hover:text-sentinel-crimson"
        >
          <LogOut className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Sign Out</span>
        </button>
      </div>
    </header>
  );
}
