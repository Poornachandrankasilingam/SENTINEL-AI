import {
  Activity,
  AlertTriangle,
  Bot,
  CheckSquare,
  FileBarChart2,
  FolderLock,
  LayoutDashboard,
  Plug,
  Radar,
  Settings,
  ShieldAlert,
  ShieldCheck
} from "lucide-react";
import { NavLink } from "react-router-dom";
import type { GraphicsQuality } from "../lib/sentinelCoreState";

interface SidebarProps {
  graphicsQuality: GraphicsQuality;
  agentsOnline: number;
}

interface NavItem {
  label: string;
  to: string;
  icon: typeof LayoutDashboard;
}

const NAV_GROUPS: Array<{ title: string; items: NavItem[] }> = [
  {
    title: "Command & Telemetry",
    items: [
      { label: "Overview Dashboard", to: "/", icon: LayoutDashboard },
      { label: "AI Application Monitoring", to: "/monitoring", icon: Activity },
      { label: "Threat Detection Center", to: "/threats", icon: ShieldAlert },
      { label: "Security Audit Center", to: "/audits", icon: ShieldCheck }
    ]
  },
  {
    title: "Agents & Response",
    items: [
      { label: "AI Agent Management", to: "/agents", icon: Bot },
      { label: "Incident Management", to: "/incidents", icon: AlertTriangle },
      { label: "Human Approval Center", to: "/approvals", icon: CheckSquare },
      { label: "Security Intelligence", to: "/intelligence", icon: Radar }
    ]
  },
  {
    title: "Governance & Platform",
    items: [
      { label: "Analytics & Reports", to: "/reports", icon: FileBarChart2 },
      { label: "Integrations", to: "/integrations", icon: Plug },
      { label: "Security Policies", to: "/policies", icon: FolderLock },
      { label: "Settings", to: "/settings", icon: Settings }
    ]
  }
];

export function Sidebar({ graphicsQuality, agentsOnline }: SidebarProps) {
  return (
    <aside className="glass-panel pointer-events-auto flex w-56 lg:w-60 shrink-0 flex-col justify-between overflow-y-auto border-y-0 border-l-0 border-r border-sentinel-cyan/15">
      <nav className="flex-1 space-y-5 px-2 py-4">
        {NAV_GROUPS.map((group) => (
          <div key={group.title}>
            <div className="mb-1.5 px-3 font-mono text-[10px] font-semibold uppercase tracking-widest text-slate-500">
              {group.title}
            </div>
            <div className="space-y-0.5">
              {group.items.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === "/"}
                    className={({ isActive }) =>
                      `flex items-center gap-2.5 rounded-r-lg border-l-2 px-3 py-2 text-xs font-medium tracking-wide transition ${
                        isActive
                          ? "active-nav border-sentinel-cyan text-sentinel-cyan"
                          : "border-transparent text-slate-300 hover:bg-white/5 hover:text-white"
                      }`
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span className="truncate">{item.label}</span>
                  </NavLink>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="m-2.5 rounded-xl border border-sentinel-cyan/15 bg-navy-900/75 p-3 font-mono text-[10px] text-slate-400">
        <div className="mb-1 flex justify-between">
          <span>ACTIVE AGENTS</span>
          <span className="text-sentinel-emerald">{agentsOnline} / 5</span>
        </div>
        <div className="mb-1 flex justify-between">
          <span>WEBGL ENGINE</span>
          <span className="text-sentinel-cyan">{graphicsQuality.toUpperCase()}</span>
        </div>
        <div className="flex justify-between">
          <span>VAULT CRYPTO</span>
          <span className="text-slate-200">FERNET + OS</span>
        </div>
      </div>
    </aside>
  );
}
