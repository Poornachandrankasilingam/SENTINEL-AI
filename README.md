# SENTINEL AI

**Standalone Agentic AI Security, Monitoring, Threat Detection, Vulnerability Auditing & Incident Response Desktop Platform**

## Architecture Overview

- **Desktop Runtime**: Tauri 2 (Windows 10/11 primary, Linux/macOS ready)
- **Frontend**: React + TypeScript + Tailwind CSS
- **Backend Sidecar**: Python + FastAPI + Pydantic + SQLAlchemy + Alembic (bound strictly to `127.0.0.1:<ephemeral_port>`)
- **Orchestration**: LangGraph Central Intelligence Engine
- **Core Agents**:
  1. `Agent 01` — AI Monitoring Agent
  2. `Agent 02` — AI Threat Detection Agent (Deterministic Rules + AI-Assisted Classification)
  3. `Agent 03` — AI Security Auditor
  4. `Agent 04` — Autonomous Response Agent (Strict Human-in-the-Loop Approval Gate)
  5. `Agent 05` — AI Security Intelligence & Reporting Agent
- **Database**: SQLite (WAL mode) default with PostgreSQL-ready SQLAlchemy/Alembic schema
- **SDKs**: Python SDK (`sdk/python`) & JavaScript/TypeScript SDK (`sdk/javascript`)

## Documentation

- [System Architecture](docs/ARCHITECTURE.md)
- [Development Progress](DEVELOPMENT_PROGRESS.md)
