# SENTINEL AI — System Architecture & Implementation Blueprint

## 1. Overview

**SENTINEL AI** is a standalone Windows 10/11 (cross-platform ready for Linux/macOS) desktop security and monitoring application for cloud-hosted and locally hosted AI applications. It combines a Tauri 2 desktop runtime, a React + TypeScript enterprise cybersecurity interface, an authenticated local FastAPI backend managed as a sidecar process, a centralized LangGraph orchestration engine, five specialized intelligent agents, a normalized SQLite/PostgreSQL-ready database, and Python/JavaScript SDKs.

---

## 2. High-Level Architecture

```text
+-------------------------------------------------------------------+
|                   Tauri 2 Desktop Runtime (Rust)                  |
|  - Ephemeral localhost port allocator (127.0.0.1:<port>)          |
|  - Per-session IPC secret & Windows Credential Manager bridge     |
|  - Python FastAPI sidecar lifecycle (start, health, crash-restart,|
|    clean shutdown / Windows Job Object termination)               |
+---------------------------------+---------------------------------+
                                  | Tauri IPC (invoke + events)
                                  v
+-------------------------------------------------------------------+
|              React + TypeScript + Tailwind UI (WebView2)          |
|  - 12 enterprise pages (Dashboard, Monitoring, Threats, Audits,   |
|    Agents, Incidents, Approvals, Intelligence, Reports,           |
|    Integrations, Policies, Settings)                              |
|  - Authenticated REST client + WebSocket real-time telemetry      |
+---------------------------------+---------------------------------+
                                  | HTTPS/HTTP on 127.0.0.1:<port>
                                  | Headers: X-Sentinel-Token + JWT
                                  v
+-------------------------------------------------------------------+
|                  FastAPI Local Backend (/api/v1)                  |
|  - Auth & RBAC (admin, analyst, viewer) + rate limiting           |
|  - Integration Connectors (OpenAI, Gemini, Claude, Azure AI,      |
|    Ollama, LM Studio, Hugging Face, vLLM) + SDK/Proxy Ingestion   |
|  - Central Risk Scoring Engine (R = 0.35S + 0.25I + 0.20C + 0.20E)|
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|           Central Intelligence Engine (LangGraph StateGraph)      |
|  - Agent Registry, Tool Permission Guard, Timeouts, Retries       |
|  - Shared Investigation State & Execution Tracing (OTel/Langfuse) |
+---+-------------+---------------+---------------+-------------+---+
    |             |               |               |             |
    v             v               v               v             v
[Agent 01]    [Agent 02]      [Agent 03]      [Agent 04]    [Agent 05]
Monitoring    Threat          Security        Autonomous    Security
Agent         Detection       Auditor         Response      Intelligence
              (Rules+LLM)     (Auth Scans)    (HITL Gate)   & Reporting
    |             |               |               |             |
    +-------------+---------------+---------------+-------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|         SQLAlchemy 2.0 + Alembic + Encrypted Sensitive Data       |
|  - SQLite default (WAL mode) | PostgreSQL-ready async/sync layer  |
|  - 15+ normalized tables, audit logs, retention, backup/restore   |
+-------------------------------------------------------------------+
```

---

## 3. Repository Layout

```text
SENTINEL AI/
├── desktop/
│   ├── src/
│   │   ├── components/       # Shared UI primitives, layout shell, auth gate, status bar
│   │   ├── pages/            # Route-level page wrappers
│   │   ├── dashboard/        # Overview dashboard charts, KPIs, live feed
│   │   ├── monitoring/       # AI app metrics, latency, tokens, event log
│   │   ├── threats/          # Threat detection center & evidence inspector
│   │   ├── audits/           # Security audit scans & vulnerability management
│   │   ├── agents/           # 5-agent control, run history, settings
│   │   ├── incidents/        # Incident timeline & correlation views
│   │   ├── approvals/        # Human-in-the-loop approval queue & confirmation
│   │   ├── intelligence/     # Security intelligence & recurring patterns
│   │   ├── reports/          # PDF/CSV report generator & downloads
│   │   ├── integrations/     # Cloud & local connector manager + SDK snippets
│   │   ├── policies/         # Security policy & risk threshold configuration
│   │   ├── settings/         # Auth, retention, backup/restore, demo mode, diagnostics
│   │   ├── lib/              # Tauri IPC bridge, API client, WebSocket client, types
│   │   └── styles/           # Tailwind & dark navy cybersecurity theme tokens
│   └── src-tauri/            # Tauri 2 Rust crate (sidecar manager, keyring, tray)
├── backend/
│   ├── api/                  # FastAPI routers (/api/v1/*) & WebSocket endpoints
│   ├── core/                 # Config, logging, exceptions, OpenTelemetry/Langfuse
│   ├── agents/
│   │   ├── monitoring/       # Agent 01 — AI Monitoring Agent
│   │   ├── threat_detection/ # Agent 02 — Deterministic + AI Threat Detection
│   │   ├── security_auditor/ # Agent 03 — Authorized Security Auditor
│   │   ├── response/         # Agent 04 — HITL Autonomous Response Planner & Executor
│   │   └── intelligence/     # Agent 05 — Correlation, Analytics & PDF/CSV Reports
│   ├── orchestration/        # LangGraph Central Intelligence Engine & tool permissions
│   ├── integrations/         # Cloud & local AI connectors + optional monitoring proxy
│   ├── security/             # Auth, JWT, RBAC, Fernet encryption, keyring, rate limit
│   ├── database/             # SQLAlchemy engine, session management, backup/restore
│   ├── models/               # SQLAlchemy ORM models (15 core tables + audit_runs)
│   ├── schemas/              # Pydantic v2 request/response/agent contracts
│   ├── services/             # Risk scoring engine, ingestion, approvals, auditing
│   └── tests/                # Pytest unit, integration, security, and API suites
├── sdk/
│   ├── python/               # Official Python telemetry SDK (`sentinel_ai_sdk`)
│   └── javascript/           # Official TypeScript/JS telemetry SDK (`@sentinel-ai/sdk`)
├── migrations/               # Alembic environment and versioned DB migrations
├── scripts/                  # Dev runner, sidecar build, DB init, security scans
├── docs/                     # Architecture, installation, API, troubleshooting docs
├── docker/                   # Optional PostgreSQL/Redis dev compose & backend container
├── DEVELOPMENT_PROGRESS.md   # Live phase-by-phase engineering tracker
└── README.md                 # Project overview and quickstart
```

---

## 4. Security & Trust Boundaries

1. **Zero Public Exposure**: The FastAPI sidecar binds exclusively to `127.0.0.1:<ephemeral_port>`.
2. **Dual Local Authentication**:
   - **Desktop IPC Token**: Generated per launch by Tauri (`X-Sentinel-Token`), verified in constant time.
   - **User Session Auth (RBAC)**: JWT-authenticated sessions (`admin`, `analyst`, `viewer`) with Argon2id/PBKDF2 password hashing and explicit admin setup.
3. **Human-in-the-Loop Enforcement**:
   - Agent 04 may analyze and propose containment actions, creating `approvals` rows with expiration timestamps.
   - `POST /api/v1/response/{id}/execute` enforces backend-verified `admin` approval, unexpired TTL, non-tampered `verification_hash`, policy compliance, and immutable `audit_logs` recording.
4. **Least-Privilege Agent Tooling**:
   - Agents receive validated Pydantic inputs and explicit allowlisted capability wrappers—never arbitrary shell execution, raw SQL execution, or unrestricted filesystem access.
   - Untrusted prompt/response inputs are isolated from instruction paths and redacted by default unless `store_raw_prompts` is explicitly enabled.
5. **Credential & Data Encryption**:
   - Connector keys and sensitive config values are encrypted via Fernet (`cryptography`) using a master key backed by OS Credential Manager (`keyring`) with DPAPI/secure local key protection fallback.

---

## 5. Phased Implementation Checklist

- **Phase 1 — Foundation**: Repo scaffold, Python/Rust/Node toolchains, FastAPI app with `/api/v1/health`, dual local auth & RBAC, all 15+ SQLAlchemy tables & initial Alembic migration, encrypted credential vault, React + Tailwind dark enterprise shell, Tauri 2 sidecar lifecycle, Phase 1 tests.
- **Phase 2 — Applications, Integrations & SDKs**: Applications & Integrations CRUD, OpenAI/Gemini/Claude/Azure/Ollama/LM Studio/HF/vLLM connectors, connection tester, Python & JS SDKs, normalized `/events/ingest`, optional authorized proxy.
- **Phase 3 — Agent 01 & Monitoring Dashboard**: Monitoring Agent telemetry, anomaly detection, metrics aggregation, live Monitoring UI & Overview charts via WebSocket.
- **Phase 4 — Agent 02 & Central Risk Scoring**: Deterministic + configurable LLM threat detection, `R = 0.35S + 0.25I + 0.20C + 0.20E`, Threat Center UI, prompt injection & PII test suite.
- **Phase 5 — Agent 03 & Security Audits**: Authorized posture auditor, Garak/PyRIT/Bandit/pip-audit adapter interfaces, Vulnerabilities management UI.
- **Phase 6 — LangGraph Orchestration & Agent 04**: `StateGraph` central engine, registry, tool permissions, retries/timeouts, incident creation & response planning.
- **Phase 7 — Approval Center & Authorized Execution**: Approval confirmation workflow, expiry & rejection handling, verified execution, rollback metadata, audit logs.
- **Phase 8 — Agent 05, Intelligence & Reporting**: Recurring pattern correlation, analytics, downloadable PDF & CSV reports, Security Policies & Settings UI.
- **Phase 9 — Security Testing, Performance & Windows Packaging**: Pytest + Playwright E2E + Bandit/pip-audit + Locust load checks, PyInstaller backend sidecar bundle, Tauri 2 Windows `.exe`/`.msi`/NSIS installer, installation & troubleshooting docs.
