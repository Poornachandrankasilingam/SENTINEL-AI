export type RoleType = "admin" | "analyst" | "viewer";

export interface User {
  id: string;
  username: string;
  email: string | null;
  full_name: string;
  role: RoleType;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface AuthStatus {
  initialized: boolean;
  ipc_token_required: boolean;
  demo_mode: boolean;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface BackendConnection {
  base_url: string;
  ipc_token: string | null;
  port: number;
  mode: "tauri" | "standalone";
  status: "starting" | "healthy" | "degraded" | "restarting" | "stopped";
  last_error: string | null;
}

export interface SystemStatus {
  status: string;
  version: string;
  environment: string;
  database_connected: boolean;
  database_dialect: string;
  encryption_ready: boolean;
  registered_agents: number;
  enabled_agents: number;
  uptime_seconds: number;
  demo_mode: boolean;
  store_raw_prompts: boolean;
  data_dir: string;
}

export interface BackupManifest {
  filename: string;
  size_bytes: number;
  sha256: string;
  created_at: string;
  label: string;
}

export interface AgentSummary {
  id: string;
  code: string;
  name: string;
  status: string;
  is_enabled: boolean;
  total_runs: number;
  last_run_at: string | null;
}

export interface DashboardOverview {
  total_applications: number;
  active_models: number;
  total_monitored_requests: number;
  detected_threats: number;
  critical_incidents: number;
  open_vulnerabilities: number;
  pending_approvals: number;
  average_latency_ms: number;
  agent_status_summary: AgentSummary[];
  severity_distribution: Record<"low" | "medium" | "high" | "critical", number>;
  recent_events: Array<{
    id: string;
    application_id: string;
    provider: string;
    model_name: string;
    status: string;
    latency_ms: number;
    total_tokens: number;
    timestamp: string;
  }>;
  recent_incidents: Array<{
    id: string;
    incident_code: string;
    title: string;
    severity: string;
    risk_score: number;
    status: string;
    created_at: string;
  }>;
  demo_mode: boolean;
}

export interface Application {
  id: string;
  name: string;
  slug: string;
  environment: string;
  app_type: string;
  description: string | null;
  owner: string | null;
  status: string;
  risk_tier: string;
  store_raw_prompts: boolean;
  is_authorized_for_audit: boolean;
  created_at: string;
  updated_at: string;
}

export interface Integration {
  id: string;
  application_id: string;
  provider: string;
  integration_method: string;
  endpoint_url: string | null;
  has_credentials: boolean;
  has_sdk_key: boolean;
  is_enabled: boolean;
  health_status: string;
  last_checked_at: string | null;
  last_error: string | null;
  config_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface ConnectorCatalogEntry {
  provider: string;
  display_name: string;
  deployment_type: "cloud" | "local";
  default_endpoint: string;
  requires_api_key: boolean;
  supported_methods: string[];
  monitoring_notes: string;
}

export interface ConnectIntegrationResponse {
  integration: Integration;
  sdk_ingestion_key: string | null;
  connection_test: {
    reachable: boolean;
    health_status: string;
    latency_ms: number;
    discovered_models: string[];
    message: string;
  } | null;
}

export interface ConnectionTestResult {
  integration_id: string;
  provider: string;
  reachable: boolean;
  health_status: string;
  latency_ms: number;
  discovered_models: string[];
  message: string;
}

export interface MonitoringEvent {
  id: string;
  application_id: string;
  model_id: string | null;
  integration_id: string | null;
  trace_id: string | null;
  span_id: string | null;
  event_type: string;
  provider: string;
  model_name: string;
  status: string;
  status_code: number | null;
  latency_ms: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  estimated_cost_usd: number;
  error_code: string | null;
  error_message: string | null;
  request_hash: string | null;
  sanitized_preview: string | null;
  metadata_json: Record<string, unknown>;
  is_demo: boolean;
  timestamp: string;
  created_at: string;
}

export interface ProviderMetricBreakdown {
  provider: string;
  request_count: number;
  error_count: number;
  error_rate: number;
  avg_latency_ms: number;
  total_tokens: number;
  estimated_cost_usd: number;
}

export interface ApplicationHealthSummary {
  application_id: string;
  application_name: string;
  environment: string;
  status: string;
  health_status: string;
  request_count: number;
  error_count: number;
  error_rate: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
  total_tokens: number;
  active_models: number;
  integrations_healthy: number;
  integrations_total: number;
}

export interface MonitoringOverviewMetrics {
  total_requests: number;
  success_requests: number;
  error_requests: number;
  error_rate: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  estimated_cost_usd: number;
  provider_breakdown: ProviderMetricBreakdown[];
  application_health: ApplicationHealthSummary[];
}

export interface MonitoringUsageResponse {
  interval: string;
  start_date: string;
  end_date: string;
  series: Array<{
    bucket: string;
    request_count: number;
    error_count: number;
    avg_latency_ms: number;
    total_tokens: number;
  }>;
}

export interface MonitoringEvaluationResponse {
  run_id: string;
  output: {
    agent_code: string;
    status: string;
    summary: string;
    findings_count: number;
    alerts: Array<{
      alert_type: string;
      severity: string;
      application_id: string;
      application_name: string;
      title: string;
      message: string;
      metric_value: number;
      threshold_value: number;
    }>;
  };
}

export interface ThreatItem {
  id: string;
  application_id: string;
  event_id: string | null;
  threat_name: string;
  threat_type: string;
  category: string;
  severity: string;
  severity_score: number;
  impact_score: number;
  confidence_score: number;
  exposure_score: number;
  risk_score: number;
  scoring_version: string;
  status: string;
  detection_method: string;
  evidence_json: Record<string, unknown>;
  recommendations_json: string[];
  is_demo: boolean;
  detected_at: string;
  created_at: string;
}

export interface ThreatAnalyzeResponse {
  run_id: string;
  analyzed_application_id: string;
  threats_detected: number;
  highest_risk_score: number;
  highest_severity: string;
  threats: ThreatItem[];
  summary: string;
}

export interface SecurityPolicy {
  id: string;
  name: string;
  description: string;
  policy_type: string;
  is_enabled: boolean;
  config_json: Record<string, unknown>;
  risk_thresholds_json: Record<string, unknown>;
  retention_days: number;
  created_at: string;
  updated_at: string;
}

export interface AuditRunItem {
  id: string;
  application_id: string;
  initiated_by: string | null;
  scan_profile: string;
  status: string;
  findings_count: number;
  summary_json: Record<string, unknown>;
  started_at: string;
  completed_at: string | null;
  created_at: string;
}

export interface VulnerabilityItem {
  id: string;
  application_id: string;
  audit_run_id: string | null;
  scanner_source: string;
  rule_id: string;
  title: string;
  category: string;
  severity: string;
  description: string;
  remediation: string;
  status: string;
  evidence_json: Record<string, unknown>;
  detected_at: string;
  resolved_at: string | null;
  created_at: string;
}

export interface AuditStartResponse {
  audit_run: AuditRunItem;
  findings: VulnerabilityItem[];
  adapter_statuses: Record<string, unknown>;
}

export interface AgentDetail {
  id: string;
  code: string;
  name: string;
  description: string;
  is_enabled: boolean;
  status: string;
  config_json: Record<string, unknown>;
  permissions_json: string[];
  last_run_at: string | null;
  total_runs: number;
  success_count: number;
  failure_count: number;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface AgentRunItem {
  id: string;
  agent_id: string;
  orchestration_run_id: string | null;
  trigger_event_id: string | null;
  status: string;
  started_at: string;
  completed_at: string | null;
  duration_ms: number | null;
  input_summary_json: Record<string, unknown>;
  output_summary_json: Record<string, unknown>;
  error_message: string | null;
  trace_id: string | null;
}

export interface IncidentItem {
  id: string;
  incident_code: string;
  title: string;
  application_id: string;
  threat_id: string | null;
  severity: string;
  risk_score: number;
  status: string;
  evidence_json: Record<string, unknown>;
  investigation_history_json: Array<Record<string, unknown>>;
  recommended_action: string | null;
  assigned_to: string | null;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ApprovalItem {
  id: string;
  incident_id: string;
  response_action_id: string;
  application_id: string;
  requesting_agent: string;
  proposed_action: string;
  action_params_json: Record<string, unknown>;
  reason: string;
  risk_level: string;
  status: string;
  requested_at: string;
  expires_at: string;
  decided_by: string | null;
  decided_at: string | null;
  decision_note: string | null;
  created_at: string;
}

export interface ResponseActionItem {
  id: string;
  incident_id: string;
  application_id: string;
  action_type: string;
  target_resource: string;
  parameters_json: Record<string, unknown>;
  rollback_supported: boolean;
  rollback_data_json: Record<string, unknown>;
  execution_status: string;
  executed_by: string | null;
  executed_at: string | null;
  result_json: Record<string, unknown>;
  error_message: string | null;
  created_at: string;
}

export interface IntelligenceSummary {
  executive_summary: string;
  metrics: Record<string, number>;
  recurring_patterns: Array<{
    threat_type: string;
    rule_id: string;
    occurrences: number;
    avg_risk_score: number;
    max_risk_score: number;
    affected_applications: string[];
  }>;
  risk_trend: Array<{
    date: string;
    threat_count: number;
    avg_risk_score: number;
    max_risk_score: number;
  }>;
  investigation_summaries: Array<{
    incident_code: string;
    title: string;
    application: string;
    severity: string;
    risk_score: number;
    status: string;
    recommended_action: string | null;
    steps_count: number;
  }>;
  recommendations: string[];
}

export interface ReportItem {
  id: string;
  title: string;
  report_type: string;
  period_start: string | null;
  period_end: string | null;
  format: "pdf" | "csv";
  status: string;
  file_path: string | null;
  summary_json: Record<string, unknown>;
  generated_by: string | null;
  created_at: string;
}
