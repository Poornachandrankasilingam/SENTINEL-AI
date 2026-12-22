import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { AgentsPage } from "./agents/AgentsPage";
import { ApprovalsPage } from "./approvals/ApprovalsPage";
import { SecurityAuditPage } from "./audits/SecurityAuditPage";
import { AuthGate } from "./components/AuthGate";
import { BootScreen } from "./components/BootScreen";
import { CommandConsole } from "./components/CommandConsole";
import { Sentinel3DScene } from "./components/Sentinel3DScene";
import { Sidebar } from "./components/Sidebar";
import { TopBar } from "./components/TopBar";
import { OverviewPage, type RobotActivityEntry } from "./dashboard/OverviewPage";
import { IncidentsPage } from "./incidents/IncidentsPage";
import { IntegrationsPage } from "./integrations/IntegrationsPage";
import { SecurityIntelligencePage } from "./intelligence/SecurityIntelligencePage";
import { ApiRequestError, SentinelApiClient } from "./lib/api";
import { getBackendConnection, restartBackendSidecar } from "./lib/ipc";
import type { CameraPreset, CoreStateKey, GraphicsQuality, LightingMood } from "./lib/sentinelCoreState";
import type {
  AuthStatus,
  BackendConnection,
  DashboardOverview,
  MonitoringUsageResponse,
  TokenResponse,
  User
} from "./lib/types";
import { MonitoringPage } from "./monitoring/MonitoringPage";
import { PoliciesPage } from "./policies/PoliciesPage";
import { ReportsPage } from "./reports/ReportsPage";
import { SettingsPage } from "./settings/SettingsPage";
import { ThreatCenterPage } from "./threats/ThreatCenterPage";

const TOKEN_STORAGE_KEY = "sentinel_ai_jwt";
const BOOT_SEEN_KEY = "sentinel_boot_seen";

function ModuleFrame({ children }: { children: ReactNode }) {
  return (
    <div className="pointer-events-auto h-full overflow-y-auto p-4">
      <div className="glass-panel-strong min-h-full rounded-2xl border border-sentinel-cyan/25 p-5">{children}</div>
    </div>
  );
}

export function App() {
  const [connection, setConnection] = useState<BackendConnection | null>(null);
  const [authStatus, setAuthStatus] = useState<AuthStatus | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [overview, setOverview] = useState<DashboardOverview | null>(null);
  const [usageSeries, setUsageSeries] = useState<MonitoringUsageResponse | null>(null);
  const [loadingOverview, setLoadingOverview] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);
  const [bootError, setBootError] = useState<string | null>(null);

  // Boot & 3D HUD State
  const [bootVisible, setBootVisible] = useState(() => {
    const isAutomated = typeof navigator !== "undefined" && Boolean(navigator.webdriver);
    if (isAutomated || sessionStorage.getItem(BOOT_SEEN_KEY)) {
      return false;
    }
    return true;
  });
  const [coreState, setCoreState] = useState<CoreStateKey>("IDLE");
  const [cameraPreset, setCameraPreset] = useState<{ preset: CameraPreset; seq: number }>({
    preset: "full",
    seq: 0
  });
  const [autoRotate, setAutoRotate] = useState(false);
  const [headTrack, setHeadTrack] = useState(true);
  const [xrayMode, setXrayMode] = useState(false);
  const [scanBeam, setScanBeam] = useState(false);
  const [lightingMood, setLightingMood] = useState<LightingMood>("cyber");
  const [graphicsQuality, setGraphicsQuality] = useState<GraphicsQuality>("high");
  const [reducedMotion, setReducedMotion] = useState(false);
  const [ttsEnabled, setTtsEnabled] = useState(true);
  const [selectedOrbitalAgentCode, setSelectedOrbitalAgentCode] = useState<string | null>(null);
  const [transmissionText, setTransmissionText] = useState(
    "SENTINEL AI systems initialized. Monitoring local and cloud AI endpoints via five autonomous agents."
  );
  const [robotActivityLog, setRobotActivityLog] = useState<RobotActivityEntry[]>([
    {
      id: "boot-init",
      timestamp: new Date().toLocaleTimeString(),
      state: "IDLE",
      action: "Core Online",
      detail: "3D holographic core calibrated and connected to local FastAPI sidecar."
    }
  ]);

  const recordRobotActivity = useCallback((state: CoreStateKey, action: string, detail: string) => {
    setCoreState(state);
    setRobotActivityLog((prev) => [
      {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        timestamp: new Date().toLocaleTimeString(),
        state,
        action,
        detail
      },
      ...prev.slice(0, 14)
    ]);
  }, []);

  const api = useMemo(() => {
    const initialConn: BackendConnection = {
      base_url: "http://127.0.0.1:8765",
      ipc_token: null,
      port: 8765,
      mode: "standalone",
      status: "starting",
      last_error: null
    };
    return new SentinelApiClient(initialConn, sessionStorage.getItem(TOKEN_STORAGE_KEY));
  }, []);

  const initializeSession = useCallback(async () => {
    setBootError(null);
    try {
      const conn = await getBackendConnection();
      api.setConnection(conn);
      setConnection(conn);

      const status = await api.authStatus();
      setAuthStatus(status);

      const savedToken = sessionStorage.getItem(TOKEN_STORAGE_KEY);
      if (savedToken && status.initialized) {
        api.setJwtToken(savedToken);
        try {
          const me = await api.me();
          setUser(me);
        } catch {
          sessionStorage.removeItem(TOKEN_STORAGE_KEY);
          api.setJwtToken(null);
          setUser(null);
        }
      }
    } catch (err) {
      setBootError(
        err instanceof ApiRequestError
          ? err.message
          : "Unable to connect to the SENTINEL AI local FastAPI sidecar."
      );
    }
  }, [api]);

  const loadOverview = useCallback(async () => {
    if (!user) return;
    setLoadingOverview(true);
    try {
      const [data, usage] = await Promise.all([
        api.dashboardOverview(),
        api.metricsUsage({ interval: "hour" }).catch(() => null)
      ]);
      setOverview(data);
      setUsageSeries(usage);
      if (data.critical_incidents > 0) {
        setCoreState((prev) => (prev === "IDLE" ? "THREAT_DETECTED" : prev));
      }
    } finally {
      setLoadingOverview(false);
    }
  }, [api, user]);

  useEffect(() => {
    void initializeSession();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!user) return;
    void loadOverview();

    const ws = api.connectWebSocket(
      (msg) => {
        if (msg.type === "threat.detected" || msg.type === "incident.created") {
          recordRobotActivity(
            "THREAT_DETECTED",
            "Security Alert",
            "New threat or correlated incident received from Central Intelligence Engine."
          );
          setTransmissionText("Alert: new threat or correlated incident received from Central Intelligence Engine.");
        } else if (msg.type === "audit.completed") {
          recordRobotActivity("SUCCESS", "Audit Complete", "Authorized posture audit finished.");
        } else if (msg.type === "event.ingested") {
          recordRobotActivity("SCANNING", "Telemetry Ingested", "Live AI event processed by monitoring pipeline.");
        }
        if (msg.type !== "pong" && msg.type !== "connection.established") {
          void loadOverview();
        }
      },
      (connected) => setWsConnected(connected)
    );
    return () => {
      ws?.close();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.id]);

  useEffect(() => {
    document.body.classList.toggle("reduced-motion", reducedMotion);
  }, [reducedMotion]);

  function handleFinishBoot() {
    sessionStorage.setItem(BOOT_SEEN_KEY, "1");
    setBootVisible(false);
  }

  function handleAuthenticated(response: TokenResponse) {
    sessionStorage.setItem(TOKEN_STORAGE_KEY, response.access_token);
    api.setJwtToken(response.access_token);
    setUser(response.user);
    setAuthStatus((prev) => (prev ? { ...prev, initialized: true } : prev));
  }

  function handleSignOut() {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    api.setJwtToken(null);
    setUser(null);
    setOverview(null);
    setWsConnected(false);
    setCoreState("IDLE");
  }

  async function handleRetryConnection() {
    const restarted = await restartBackendSidecar();
    setConnection(restarted);
    await initializeSession();
  }

  function handleLightingMoodChange(mood: LightingMood) {
    setLightingMood(mood);
    if (mood === "threat") {
      recordRobotActivity("THREAT_DETECTED", "Lighting Mood", "Switched core mood to Threat Red defense posture.");
    } else if (mood === "cyber") {
      recordRobotActivity("IDLE", "Lighting Mood", "Restored Cyber Cyan nominal lighting.");
    } else {
      recordRobotActivity(coreState, "Lighting Mood", `Switched studio lighting to ${mood}.`);
    }
  }

  const agentsOnlineCount = overview
    ? overview.agent_status_summary.filter((a) => a.is_enabled).length
    : 5;

  return (
    <div className="relative h-screen w-screen overflow-hidden bg-navy-950 text-slate-100">
      {/* Subtle HUD Scanline & Vignette Overlay */}
      <div className="hud-scanlines" />

      {/* Persistent Live 3D WebGL Command Centre Backdrop */}
      <Sentinel3DScene
        coreState={coreState}
        cameraPreset={cameraPreset}
        autoRotate={autoRotate}
        headTrack={headTrack}
        xrayMode={xrayMode}
        scanBeam={scanBeam}
        lightingMood={lightingMood}
        graphicsQuality={graphicsQuality}
        reducedMotion={reducedMotion}
        interactiveNodes={Boolean(user)}
        onSelectAgentCode={(code) => {
          setSelectedOrbitalAgentCode(code);
          recordRobotActivity("ANALYZING", "Orbital Node Inspected", `Focused 3D node for ${code}.`);
        }}
      />

      {bootVisible && <BootScreen onComplete={handleFinishBoot} />}

      {bootError ? (
        <div className="relative z-20 flex h-full items-center justify-center px-4">
          <div className="glass-panel-strong max-w-md rounded-2xl border border-sentinel-crimson/40 p-6 text-center">
            <AlertTriangle className="mx-auto h-8 w-8 text-sentinel-crimson" />
            <h1 className="mt-3 font-display text-base font-bold tracking-wider text-white">
              Local Sidecar Connection Unavailable
            </h1>
            <p className="mt-2 text-xs leading-relaxed text-slate-300">{bootError}</p>
            <button
              type="button"
              onClick={handleRetryConnection}
              className="mt-5 inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-sentinel-blue to-sentinel-cyan px-4 py-2 font-display text-xs font-bold text-navy-950 hover:brightness-110"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              <span>Retry Backend Connection</span>
            </button>
          </div>
        </div>
      ) : !connection || !authStatus ? (
        <div className="relative z-20 flex h-full items-center justify-center font-mono text-xs text-sentinel-cyan">
          Initializing SENTINEL AI secure sidecar...
        </div>
      ) : !user ? (
        <AuthGate api={api} authStatus={authStatus} onAuthenticated={handleAuthenticated} />
      ) : (
        <BrowserRouter>
          <div className="relative z-10 flex h-full flex-col pointer-events-none">
            <TopBar
              user={user}
              connection={connection}
              wsConnected={wsConnected}
              demoMode={overview?.demo_mode ?? authStatus.demo_mode}
              coreState={coreState}
              agentsOnline={agentsOnlineCount}
              onRefresh={() => void loadOverview()}
              onSignOut={handleSignOut}
            />

            <div className="flex min-h-0 flex-1 overflow-hidden">
              <Sidebar graphicsQuality={graphicsQuality} agentsOnline={agentsOnlineCount} />

              <main className="relative flex min-w-0 flex-1 flex-col overflow-hidden">
                <Routes>
                  <Route
                    path="/"
                    element={
                      <OverviewPage
                        data={overview}
                        usage={usageSeries}
                        loading={loadingOverview}
                        transmissionText={transmissionText}
                        coreState={coreState}
                        robotActivityLog={robotActivityLog}
                        selectedOrbitalAgentCode={selectedOrbitalAgentCode}
                        autoRotate={autoRotate}
                        headTrack={headTrack}
                        xrayMode={xrayMode}
                        scanBeam={scanBeam}
                        lightingMood={lightingMood}
                        onCoreStateChange={(nextState) =>
                          recordRobotActivity(nextState, "Core State Switch", `Manual transition to ${nextState}.`)
                        }
                        onCameraPreset={(preset) => {
                          setCameraPreset((prev) => ({ preset, seq: prev.seq + 1 }));
                          recordRobotActivity(coreState, "Camera Preset", `Adjusted 3D camera view to ${preset}.`);
                        }}
                        onToggleAutoRotate={() => {
                          setAutoRotate((v) => {
                            const next = !v;
                            recordRobotActivity(coreState, "Auto-Rotate", next ? "Enabled 3D orbital camera rotation." : "Paused 3D orbital rotation.");
                            return next;
                          });
                        }}
                        onToggleHeadTrack={() => {
                          setHeadTrack((v) => {
                            const next = !v;
                            recordRobotActivity(coreState, "Head Tracking", next ? "Enabled live mouse head tracking." : "Locked robot head orientation.");
                            return next;
                          });
                        }}
                        onToggleXRay={() => {
                          setXrayMode((v) => {
                            const next = !v;
                            recordRobotActivity("ANALYZING", "Armor X-Ray", next ? "Expanded titanium chassis plates into X-Ray view." : "Re-sealed titanium chassis plates.");
                            return next;
                          });
                        }}
                        onToggleScanBeam={() => {
                          setScanBeam((v) => {
                            const next = !v;
                            recordRobotActivity(next ? "SCANNING" : "IDLE", "Laser Scan", next ? "Activated vertical holographic scan laser." : "Deactivated laser scan plane.");
                            return next;
                          });
                        }}
                        onLightingMoodChange={handleLightingMoodChange}
                        onCloseOrbitalAgent={() => setSelectedOrbitalAgentCode(null)}
                      />
                    }
                  />
                  <Route
                    path="/monitoring"
                    element={
                      <ModuleFrame>
                        <MonitoringPage api={api} currentUser={user} />
                      </ModuleFrame>
                    }
                  />
                  <Route
                    path="/threats"
                    element={
                      <ModuleFrame>
                        <ThreatCenterPage api={api} currentUser={user} />
                      </ModuleFrame>
                    }
                  />
                  <Route
                    path="/audits"
                    element={
                      <ModuleFrame>
                        <SecurityAuditPage api={api} currentUser={user} />
                      </ModuleFrame>
                    }
                  />
                  <Route
                    path="/agents"
                    element={
                      <ModuleFrame>
                        <AgentsPage api={api} currentUser={user} />
                      </ModuleFrame>
                    }
                  />
                  <Route
                    path="/incidents"
                    element={
                      <ModuleFrame>
                        <IncidentsPage api={api} currentUser={user} />
                      </ModuleFrame>
                    }
                  />
                  <Route
                    path="/approvals"
                    element={
                      <ModuleFrame>
                        <ApprovalsPage api={api} currentUser={user} />
                      </ModuleFrame>
                    }
                  />
                  <Route
                    path="/intelligence"
                    element={
                      <ModuleFrame>
                        <SecurityIntelligencePage api={api} />
                      </ModuleFrame>
                    }
                  />
                  <Route
                    path="/reports"
                    element={
                      <ModuleFrame>
                        <ReportsPage api={api} currentUser={user} />
                      </ModuleFrame>
                    }
                  />
                  <Route
                    path="/integrations"
                    element={
                      <ModuleFrame>
                        <IntegrationsPage api={api} currentUser={user} />
                      </ModuleFrame>
                    }
                  />
                  <Route
                    path="/policies"
                    element={
                      <ModuleFrame>
                        <PoliciesPage api={api} currentUser={user} />
                      </ModuleFrame>
                    }
                  />
                  <Route
                    path="/settings"
                    element={
                      <ModuleFrame>
                        <SettingsPage
                          api={api}
                          currentUser={user}
                          graphicsQuality={graphicsQuality}
                          reducedMotion={reducedMotion}
                          ttsEnabled={ttsEnabled}
                          onChangeGraphicsQuality={setGraphicsQuality}
                          onToggleReducedMotion={setReducedMotion}
                          onToggleTts={setTtsEnabled}
                        />
                      </ModuleFrame>
                    }
                  />
                  <Route path="*" element={<Navigate to="/" replace />} />
                </Routes>
              </main>
            </div>

            <CommandConsole
              overview={overview}
              ttsEnabled={ttsEnabled}
              onCoreStateChange={(nextState) =>
                recordRobotActivity(nextState, "Command Console", `Robot transitioned to ${nextState}.`)
              }
              onTransmission={setTransmissionText}
            />
          </div>
        </BrowserRouter>
      )}
    </div>
  );
}

export default App;
