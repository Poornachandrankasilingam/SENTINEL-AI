import type {
  AgentDetail,
  AgentRunItem,
  Application,
  ApprovalItem,
  AuditRunItem,
  AuditStartResponse,
  AuthStatus,
  BackendConnection,
  BackupManifest,
  ConnectIntegrationResponse,
  ConnectionTestResult,
  ConnectorCatalogEntry,
  DashboardOverview,
  IncidentItem,
  Integration,
  IntelligenceSummary,
  MonitoringEvaluationResponse,
  MonitoringEvent,
  MonitoringOverviewMetrics,
  MonitoringUsageResponse,
  ReportItem,
  ResponseActionItem,
  RoleType,
  SecurityPolicy,
  SystemStatus,
  ThreatAnalyzeResponse,
  ThreatItem,
  TokenResponse,
  User,
  VulnerabilityItem
} from "./types";

export class ApiRequestError extends Error {
  status: number;
  errorCode: string;
  details: unknown;

  constructor(message: string, status: number, errorCode = "API_ERROR", details: unknown = null) {
    super(message);
    this.status = status;
    this.errorCode = errorCode;
    this.details = details;
  }
}

export class SentinelApiClient {
  private connection: BackendConnection;
  private jwtToken: string | null = null;

  constructor(connection: BackendConnection, jwtToken: string | null = null) {
    this.connection = connection;
    this.jwtToken = jwtToken;
  }

  setConnection(connection: BackendConnection): void {
    this.connection = connection;
  }

  setJwtToken(token: string | null): void {
    this.jwtToken = token;
  }

  getBaseUrl(): string {
    return this.connection.base_url;
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers || {});
    if (!headers.has("Content-Type") && init.body) {
      headers.set("Content-Type", "application/json");
    }
    if (this.connection.ipc_token) {
      headers.set("X-Sentinel-Token", this.connection.ipc_token);
    }
    if (this.jwtToken) {
      headers.set("Authorization", `Bearer ${this.jwtToken}`);
    }

    const response = await fetch(`${this.connection.base_url}/api/v1${path}`, {
      ...init,
      headers
    });

    const text = await response.text();
    const data = text ? JSON.parse(text) : null;

    if (!response.ok) {
      throw new ApiRequestError(
        data?.message || `Request failed with status ${response.status}`,
        response.status,
        data?.error_code || "API_ERROR",
        data?.details ?? null
      );
    }
    return data as T;
  }

  health(): Promise<{ status: string; service: string; version: string; timestamp: string }> {
    return this.request("/health");
  }

  authStatus(): Promise<AuthStatus> {
    return this.request("/auth/status");
  }

  setupAdmin(payload: {
    username: string;
    full_name: string;
    email?: string;
    password: string;
  }): Promise<TokenResponse> {
    return this.request("/auth/setup", { method: "POST", body: JSON.stringify(payload) });
  }

  login(payload: { username: string; password: string }): Promise<TokenResponse> {
    return this.request("/auth/login", { method: "POST", body: JSON.stringify(payload) });
  }

  me(): Promise<User> {
    return this.request("/auth/me");
  }

  listUsers(): Promise<User[]> {
    return this.request("/auth/users");
  }

  createUser(payload: {
    username: string;
    full_name: string;
    email?: string;
    password: string;
    role: RoleType;
  }): Promise<User> {
    return this.request("/auth/users", { method: "POST", body: JSON.stringify(payload) });
  }

  systemStatus(): Promise<SystemStatus> {
    return this.request("/system/status");
  }

  dashboardOverview(): Promise<DashboardOverview> {
    return this.request("/dashboard/overview");
  }

  listBackups(): Promise<BackupManifest[]> {
    return this.request("/system/backups");
  }

  createBackup(label = "manual"): Promise<BackupManifest> {
    return this.request("/system/backup", { method: "POST", body: JSON.stringify({ label }) });
  }

  restoreBackup(filename: string): Promise<{ restored_from: string; restored_at: string }> {
    return this.request("/system/restore", { method: "POST", body: JSON.stringify({ filename }) });
  }

  // Applications & Integrations (Phase 2)
  listApplications(): Promise<Application[]> {
    return this.request("/applications");
  }

  createApplication(payload: {
    name: string;
    environment: string;
    app_type: string;
    description?: string;
    risk_tier?: string;
    store_raw_prompts?: boolean;
    is_authorized_for_audit?: boolean;
  }): Promise<Application> {
    return this.request("/applications", { method: "POST", body: JSON.stringify(payload) });
  }

  deleteApplication(applicationId: string): Promise<void> {
    return this.request(`/applications/${applicationId}`, { method: "DELETE" });
  }

  connectIntegration(
    applicationId: string,
    payload: {
      provider: string;
      integration_method: string;
      endpoint_url?: string;
      api_key?: string;
      default_model?: string;
      proxy_authorized?: boolean;
      test_on_connect?: boolean;
    }
  ): Promise<ConnectIntegrationResponse> {
    return this.request(`/applications/${applicationId}/connect`, {
      method: "POST",
      body: JSON.stringify(payload)
    });
  }

  listConnectorCatalog(): Promise<ConnectorCatalogEntry[]> {
    return this.request("/integrations/catalog");
  }

  listIntegrations(applicationId?: string): Promise<Integration[]> {
    const query = applicationId ? `?application_id=${encodeURIComponent(applicationId)}` : "";
    return this.request(`/integrations${query}`);
  }

  testIntegration(integrationId: string): Promise<ConnectionTestResult> {
    return this.request(`/integrations/${integrationId}/test`, { method: "POST" });
  }

  enableIntegration(integrationId: string): Promise<Integration> {
    return this.request(`/integrations/${integrationId}/enable`, { method: "POST" });
  }

  disableIntegration(integrationId: string): Promise<Integration> {
    return this.request(`/integrations/${integrationId}/disable`, { method: "POST" });
  }

  rotateIntegrationKey(integrationId: string): Promise<{ integration_id: string; sdk_ingestion_key: string }> {
    return this.request(`/integrations/${integrationId}/rotate-key`, { method: "POST" });
  }

  deleteIntegration(integrationId: string): Promise<void> {
    return this.request(`/integrations/${integrationId}`, { method: "DELETE" });
  }

  listEvents(params: { application_id?: string; provider?: string; start_date?: string; end_date?: string; limit?: number } = {}): Promise<MonitoringEvent[]> {
    const qs = new URLSearchParams();
    if (params.application_id) qs.set("application_id", params.application_id);
    if (params.provider) qs.set("provider", params.provider);
    if (params.start_date) qs.set("start_date", params.start_date);
    if (params.end_date) qs.set("end_date", params.end_date);
    if (params.limit) qs.set("limit", String(params.limit));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request(`/events${suffix}`);
  }

  metricsOverview(params: { application_id?: string; provider?: string; start_date?: string; end_date?: string } = {}): Promise<MonitoringOverviewMetrics> {
    const qs = new URLSearchParams();
    if (params.application_id) qs.set("application_id", params.application_id);
    if (params.provider) qs.set("provider", params.provider);
    if (params.start_date) qs.set("start_date", params.start_date);
    if (params.end_date) qs.set("end_date", params.end_date);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request(`/metrics/overview${suffix}`);
  }

  metricsUsage(params: { application_id?: string; provider?: string; interval?: "hour" | "day"; start_date?: string; end_date?: string } = {}): Promise<MonitoringUsageResponse> {
    const qs = new URLSearchParams();
    if (params.application_id) qs.set("application_id", params.application_id);
    if (params.provider) qs.set("provider", params.provider);
    if (params.interval) qs.set("interval", params.interval);
    if (params.start_date) qs.set("start_date", params.start_date);
    if (params.end_date) qs.set("end_date", params.end_date);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request(`/metrics/usage${suffix}`);
  }

  evaluateMonitoring(applicationId?: string): Promise<MonitoringEvaluationResponse> {
    const qs = applicationId ? `?application_id=${encodeURIComponent(applicationId)}` : "";
    return this.request(`/metrics/evaluate${qs}`, { method: "POST" });
  }

  // Threat Detection & Policies (Phase 4)
  listThreats(params: { application_id?: string; severity?: string; threat_type?: string } = {}): Promise<ThreatItem[]> {
    const qs = new URLSearchParams();
    if (params.application_id) qs.set("application_id", params.application_id);
    if (params.severity) qs.set("severity", params.severity);
    if (params.threat_type) qs.set("threat_type", params.threat_type);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request(`/threats${suffix}`);
  }

  analyzeThreats(payload: {
    application_id: string;
    prompt_text?: string;
    response_text?: string;
    event_id?: string;
  }): Promise<ThreatAnalyzeResponse> {
    return this.request("/threats/analyze", { method: "POST", body: JSON.stringify(payload) });
  }

  investigateThreat(threatId: string): Promise<ThreatItem> {
    return this.request(`/threats/${threatId}/investigate`, { method: "POST" });
  }

  listPolicies(): Promise<SecurityPolicy[]> {
    return this.request("/policies");
  }

  updatePolicy(
    policyId: string,
    payload: {
      is_enabled?: boolean;
      retention_days?: number;
      config_json?: Record<string, unknown>;
      risk_thresholds_json?: Record<string, unknown>;
    }
  ): Promise<SecurityPolicy> {
    return this.request(`/policies/${policyId}`, { method: "PATCH", body: JSON.stringify(payload) });
  }

  // Security Audits & Vulnerabilities (Phase 5)
  startAudit(applicationId: string, scanProfile: "standard" | "deep" | "dependency" = "standard"): Promise<AuditStartResponse> {
    return this.request("/audits/start", {
      method: "POST",
      body: JSON.stringify({ application_id: applicationId, scan_profile: scanProfile })
    });
  }

  listAudits(applicationId?: string): Promise<AuditRunItem[]> {
    const qs = applicationId ? `?application_id=${encodeURIComponent(applicationId)}` : "";
    return this.request(`/audits${qs}`);
  }

  listVulnerabilities(params: { application_id?: string; severity?: string; status?: string } = {}): Promise<VulnerabilityItem[]> {
    const qs = new URLSearchParams();
    if (params.application_id) qs.set("application_id", params.application_id);
    if (params.severity) qs.set("severity", params.severity);
    if (params.status) qs.set("status", params.status);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request(`/vulnerabilities${suffix}`);
  }

  updateVulnerability(
    vulnerabilityId: string,
    status: "open" | "acknowledged" | "in_progress" | "resolved" | "false_positive",
    remediationNote?: string
  ): Promise<VulnerabilityItem> {
    return this.request(`/vulnerabilities/${vulnerabilityId}`, {
      method: "PATCH",
      body: JSON.stringify({ status, remediation_note: remediationNote })
    });
  }

  // Agents, Orchestration, Incidents & Approvals (Phase 6-7)
  listAgents(): Promise<AgentDetail[]> {
    return this.request("/agents");
  }

  updateAgentSettings(
    agentId: string,
    payload: { is_enabled?: boolean; config_json?: Record<string, unknown> }
  ): Promise<AgentDetail> {
    return this.request(`/agents/${agentId}/settings`, { method: "PATCH", body: JSON.stringify(payload) });
  }

  runAgent(agentId: string, payload: { application_id?: string; incident_id?: string } = {}): Promise<{ run_id: string; output: Record<string, unknown> }> {
    return this.request(`/agents/${agentId}/run`, { method: "POST", body: JSON.stringify(payload) });
  }

  listAgentRuns(agentId: string): Promise<AgentRunItem[]> {
    return this.request(`/agents/${agentId}/runs`);
  }

  runOrchestration(payload: {
    application_id: string;
    prompt_text?: string;
    run_audit?: boolean;
  }): Promise<Record<string, unknown>> {
    return this.request("/orchestration/process", { method: "POST", body: JSON.stringify(payload) });
  }

  listIncidents(params: { application_id?: string; severity?: string; status?: string } = {}): Promise<IncidentItem[]> {
    const qs = new URLSearchParams();
    if (params.application_id) qs.set("application_id", params.application_id);
    if (params.severity) qs.set("severity", params.severity);
    if (params.status) qs.set("status", params.status);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request(`/incidents${suffix}`);
  }

  investigateIncident(
    incidentId: string,
    preferredAction?: "block_pattern" | "rate_limit" | "isolate_integration"
  ): Promise<{ incident: IncidentItem; agent_output: Record<string, unknown> }> {
    return this.request(`/incidents/${incidentId}/investigate`, {
      method: "POST",
      body: JSON.stringify({ preferred_action: preferredAction })
    });
  }

  listApprovals(statusFilter?: string): Promise<ApprovalItem[]> {
    const qs = statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : "";
    return this.request(`/approvals${qs}`);
  }

  approveAction(approvalId: string, decisionNote: string): Promise<ApprovalItem> {
    return this.request(`/approvals/${approvalId}/approve`, {
      method: "POST",
      body: JSON.stringify({ decision_note: decisionNote, confirm_execution_risk: true })
    });
  }

  rejectAction(approvalId: string, decisionNote: string): Promise<ApprovalItem> {
    return this.request(`/approvals/${approvalId}/reject`, {
      method: "POST",
      body: JSON.stringify({ decision_note: decisionNote, confirm_execution_risk: false })
    });
  }

  listResponseActions(): Promise<ResponseActionItem[]> {
    return this.request("/response/actions");
  }

  executeResponseAction(responseActionId: string): Promise<ResponseActionItem> {
    return this.request(`/response/${responseActionId}/execute`, { method: "POST" });
  }

  rollbackResponseAction(responseActionId: string): Promise<ResponseActionItem> {
    return this.request(`/response/${responseActionId}/rollback`, { method: "POST" });
  }

  // Intelligence & Reports (Phase 8)
  intelligenceSummary(periodDays = 30): Promise<IntelligenceSummary> {
    return this.request(`/intelligence/summary?period_days=${periodDays}`);
  }

  listReports(): Promise<ReportItem[]> {
    return this.request("/reports");
  }

  generateReport(payload: {
    report_type: string;
    format: "pdf" | "csv";
    period_days: number;
    title?: string;
  }): Promise<ReportItem> {
    return this.request("/reports/generate", { method: "POST", body: JSON.stringify(payload) });
  }

  async downloadReportBlob(reportId: string): Promise<Blob> {
    const headers = new Headers();
    if (this.connection.ipc_token) {
      headers.set("X-Sentinel-Token", this.connection.ipc_token);
    }
    if (this.jwtToken) {
      headers.set("Authorization", `Bearer ${this.jwtToken}`);
    }
    const resp = await fetch(`${this.connection.base_url}/api/v1/reports/${reportId}/download`, { headers });
    if (!resp.ok) {
      throw new ApiRequestError(`Download failed (${resp.status})`, resp.status);
    }
    return resp.blob();
  }

  connectWebSocket(
    onEvent: (msg: { type: string; payload: Record<string, unknown> }) => void,
    onStateChange?: (connected: boolean) => void
  ): WebSocket | null {
    if (!this.jwtToken) return null;
    const wsBase = this.connection.base_url.replace(/^http/i, "ws");
    const params = new URLSearchParams({ token: this.jwtToken });
    if (this.connection.ipc_token) {
      params.set("ipc_token", this.connection.ipc_token);
    }
    const ws = new WebSocket(`${wsBase}/api/v1/ws/events?${params.toString()}`);
    ws.onopen = () => onStateChange?.(true);
    ws.onclose = () => onStateChange?.(false);
    ws.onerror = () => onStateChange?.(false);
    ws.onmessage = (event) => {
      try {
        onEvent(JSON.parse(event.data));
      } catch {
        // ignore malformed frames
      }
    };
    return ws;
  }
}
