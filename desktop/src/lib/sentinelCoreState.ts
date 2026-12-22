export type CoreStateKey =
  | "IDLE"
  | "LISTENING"
  | "THINKING"
  | "SPEAKING"
  | "ANALYZING"
  | "SCANNING"
  | "THREAT_DETECTED"
  | "ALERT"
  | "SUCCESS";

export type CameraPreset = "full" | "closeup" | "side" | "top" | "reset";
export type LightingMood = "cyber" | "stealth" | "threat" | "silver";
export type GraphicsQuality = "low" | "medium" | "high";

export interface CoreStateConfig {
  color: number;
  hex: string;
  speed: number;
  breathe: number;
  label: CoreStateKey;
}

export const CORE_STATES: Record<CoreStateKey, CoreStateConfig> = {
  IDLE: { color: 0x00f0ff, hex: "#00f0ff", speed: 1.0, breathe: 1.0, label: "IDLE" },
  LISTENING: { color: 0x1a8cff, hex: "#1a8cff", speed: 1.4, breathe: 1.2, label: "LISTENING" },
  THINKING: { color: 0xb366ff, hex: "#b366ff", speed: 2.2, breathe: 1.3, label: "THINKING" },
  SPEAKING: { color: 0x00f0ff, hex: "#00f0ff", speed: 1.9, breathe: 1.5, label: "SPEAKING" },
  ANALYZING: { color: 0x1a8cff, hex: "#1a8cff", speed: 2.5, breathe: 1.1, label: "ANALYZING" },
  SCANNING: { color: 0x00ff9d, hex: "#00ff9d", speed: 2.8, breathe: 1.0, label: "SCANNING" },
  THREAT_DETECTED: { color: 0xff2a55, hex: "#ff2a55", speed: 4.0, breathe: 2.2, label: "THREAT_DETECTED" },
  ALERT: { color: 0xff2a55, hex: "#ff2a55", speed: 4.6, breathe: 2.5, label: "ALERT" },
  SUCCESS: { color: 0x00ff9d, hex: "#00ff9d", speed: 1.5, breathe: 1.0, label: "SUCCESS" }
};

export interface OrbitalAgentMeta {
  code: string;
  short: string;
  color: string;
  hex: number;
  route: string;
  description: string;
}

export const ORBITAL_AGENTS_META: OrbitalAgentMeta[] = [
  {
    code: "agent_01_monitoring",
    short: "Monitoring",
    color: "#00f0ff",
    hex: 0x00f0ff,
    route: "/monitoring",
    description: "Monitors live AI traffic, token throughput, latency, errors, and provider availability."
  },
  {
    code: "agent_02_threat_detection",
    short: "Threat Det.",
    color: "#ff2a55",
    hex: 0xff2a55,
    route: "/threats",
    description: "Detects prompt injection, jailbreaks, secret/PII leakage, and abnormal tool invocations."
  },
  {
    code: "agent_03_security_auditor",
    short: "Sec. Auditor",
    color: "#1a8cff",
    hex: 0x1a8cff,
    route: "/audits",
    description: "Audits explicitly authorized AI apps, credentials, transport security, and guardrails."
  },
  {
    code: "agent_04_response",
    short: "Response",
    color: "#ff9900",
    hex: 0xff9900,
    route: "/approvals",
    description: "Correlates incidents and prepares containment actions gated by Human-in-the-Loop approval."
  },
  {
    code: "agent_05_intelligence",
    short: "Intelligence",
    color: "#b366ff",
    hex: 0xb366ff,
    route: "/intelligence",
    description: "Correlates recurring attack patterns, risk trend analytics, and PDF/CSV reporting."
  }
];
