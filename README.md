# TraceRoot AI — Level 2 Incident Intelligence & Safe Remediation Platform

TraceRoot AI is a read-only, evidence-driven incident intelligence, root-cause diagnosis, safe remediation recommendation, and human approval platform built for the **SHAASTRA 2027 Self-Healing Platform Hackathon (Level 2)**.

**End-to-end Level 2 workflow:**

`Observe → Detect → Investigate → Diagnose → Recommend → Assess Risk → Generate Approval Package → Human Approval Gate`

> **Strict Safety Boundary:** TraceRoot AI NEVER executes remediations, shell commands, SQL mutations, infrastructure deployments, service restarts, or repository writes. Even after a human approves a recommendation, `execution_status` remains permanently locked to `NOT_EXECUTED` in backend logic, tool adapters, Pydantic schemas, and API authorization.

## 1. Architecture & Technology Stack

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | React 19, Vite, TypeScript, Tailwind CSS, Recharts, React Flow | 10-page interactive dashboard, dependency graph, custom bundle runner, and Human Approval Gate |
| Backend | Python 3.9+ / 3.12, FastAPI, Pydantic v2, LangGraph | Stateful 13-node investigation & planning workflow, schema validation, read-only authorization, and reporting |
| Persistence | SQLAlchemy (SQLite locally / PostgreSQL in Docker Compose) | Incident reports, approval packages, human decision history, and immutable audit logs |
| AI Reasoning | Deterministic local inference engine + optional IBM `watsonx.ai` SDK | Candidate hypothesis enrichment and structured advisory support behind strict JSON validation |
| Read-Only Connectors | Local Incident Bundles, GitHub, Google Cloud Logging, IBM Instana, Prometheus | Bounded read-only telemetry & repository artifact retrieval |

```mermaid
flowchart LR
  UI[React + Vite Dashboard] --> API[FastAPI + Authz + Schema Validator]
  API --> DB[(PostgreSQL / SQLite + Audit Log)]
  API --> LG[LangGraph 13-Stage Workflow]
  LG --> SAFE[Redaction + Injection Guard + Read-Only Gate]
  LG --> ENG[Autonomous Telemetry & Artifact Investigator]
  LG --> AI[Mock / Optional IBM watsonx.ai SDK]
  LG --> SRC[Read-Only Adapters: Bundle, GitHub, GCP, Instana, Prometheus]
  LG --> PKG[Validated JSON, Markdown & HTML Approval Packages]
  PKG --> GATE[Human Approval Gate: Approve / Reject / Further Investigation]
  GATE -. "execution_status = NOT_EXECUTED" .-> STOP[Stop Without Execution]
```

## 2. Quick Start

### One-Command Docker Compose Setup (PostgreSQL + Full Stack)

```bash
cp .env.example .env
docker compose up --build
```

Open `http://localhost:8000` for the TraceRoot AI dashboard and `http://localhost:8000/docs` for interactive OpenAPI documentation. Set `INSTALL_WATSONX=true` in `.env` before building if IBM watsonx.ai SDK support is required.

### Local Development Setup

**1. Backend (FastAPI + LangGraph):**

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
# Optional IBM watsonx.ai SDK:
# pip install -r backend/requirements-watsonx.txt
PYTHONPATH=backend uvicorn app.main:app --reload --port 8000
```

**2. Frontend (React + Vite):**

```bash
npm install
npm run dev
```

Open `http://localhost:5173`. Local development automatically uses `traceroot.db` (SQLite) when `DATABASE_URL` is unset.

## 3. Environment Configuration

Copy `.env.example` to `.env`. Never commit `.env` or place credentials in frontend `VITE_*` variables.

| Variable | Purpose | Default |
|---|---|---|
| `LLM_PROVIDER` | `auto` (uses configured OpenAI/Grok/watsonx, else deterministic), `multi`, `openai`, `grok`, `watsonx`, or `mock` | `auto` |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Optional OpenAI (ChatGPT) API key and model ID | unset (`gpt-4o-mini`) |
| `GROK_API_KEY` (or `XAI_API_KEY`), `GROK_MODEL` | Optional xAI (Grok) API key and model ID | unset (`grok-3-mini`) |
| `WATSONX_API_KEY`, `WATSONX_URL`, `WATSONX_PROJECT_ID`, `WATSONX_MODEL_ID` | Optional IBM watsonx.ai model credentials and ID (works via SDK or REST) | unset |
| `WATSONX_TEMPERATURE`, `WATSONX_MAX_TOKENS` | Model generation parameters | `0` / `450` |
| `APPROVAL_API_TOKEN` | Optional bearer/header token required for `/approval` & `/reinvestigate` | unset (role check active) |
| `GITHUB_TOKEN`, `GITHUB_REPOSITORY` | Optional read-only GitHub commit adapter (`owner/repo`) | unset |
| `GCP_PROJECT_ID`, `GOOGLE_APPLICATION_CREDENTIALS` | Optional read-only Google Cloud Logging adapter | unset |
| `INSTANA_BASE_URL`, `INSTANA_API_TOKEN` | Optional read-only IBM Instana service catalog adapter | unset |
| `PROMETHEUS_URL` | Optional read-only Prometheus `/api/v1/query` endpoint | unset |
| `DATABASE_URL` | SQLAlchemy store (`sqlite:///./traceroot.db` or Postgres URI) | `sqlite:///./traceroot.db` |
| `CORS_ORIGINS` | Allowed frontend origins (comma-separated, e.g., Vercel URL) | `http://localhost:5173` |
| `VITE_API_URL` | Frontend-only (Vercel): Render backend URL without trailing slash | empty (same-origin / Vite proxy) |
| `MAX_TOOL_CALLS`, `MAX_INVESTIGATION_LOOPS`, `MAX_INVESTIGATION_SECONDS` | Server-side retrieval and runtime caps | `10` / `2` / `60` |

## 4. Dashboard Pages & Capabilities

1. **Overview (`/`):** Total investigated incidents, active incidents, false alarms, root causes identified, average investigation time, pending approvals, approved/rejected counts, remediations not executed (`0 executed`), severity distribution, confidence trend chart, failure domain chart, and read-only source connection status.
2. **Incident Explorer (`/incidents` & `/incidents/:id`):** Search and filter by severity, failure domain, and approval status; inspect root-cause diagnosis, causal chain, competing hypotheses, missing evidence, proposed patch, risk matrix, and export buttons.
3. **Investigation Timeline (`/timeline`):** Chronological view of investigation steps, tool calls, and confidence shifts.
4. **Evidence Explorer (`/evidence`):** Redacted, SHA-256 hashed, provenance-tagged records (`DEMO` vs `LIVE`) with prompt-injection flags and claim linkage.
5. **Dependency Map (`/dependencies`):** Interactive React Flow topology showing upstream dependencies, affected services, downstream consumers, and blast radius.
6. **Investigation Trace (`/trace`):** Auditable step-by-step trace table with `Export Trace JSON`.
7. **Scenario Lab (`/scenarios`):** 12 telemetry-only incident bundles (9 failure classes + false alarm + insufficient evidence + conflicting evidence) plus a **Custom / Unseen JSON Bundle Runner** (paste or upload `.json` files).
8. **Remediation Recommendations (`/remediations`):** Minimal corrective proposals, unified-diff patch previews, technical justification, alternatives, validation checks, and rollback plans.
9. **Approval Packages (`/approvals`):** Dedicated **Human Approval Gate** with reviewer identity & role enforcement, `APPROVE`, `REJECT`, and `REQUEST_FURTHER_INVESTIGATION` actions, read-only re-investigation trigger, decision history, and JSON/HTML/Markdown exports.
10. **Integrations & Settings (`/settings`):** Provider status, token/tool usage summary, investigation limits, read-only connectors, and live security audit log.

## 5. API Reference

- `GET /api/health` — Service health, `read_only: true`, `execution_enabled: false`.
- `GET /api/scenarios` — List all 12 telemetry-only practice scenarios.
- `GET /api/incidents`, `GET /api/incidents/{id}` — List or retrieve full incident results.
- `POST /api/investigations` — Investigate `{ "scenario_id": "..." }`, `{ "bundle": {...} }`, or `{ "signal": {...} }`.
- `GET /api/incidents/{id}/approval-package` — Validated JSON approval package (`?download=1`).
- `GET /api/incidents/{id}/approval-package/markdown` — Human-readable Markdown report (`?download=1`).
- `GET /api/incidents/{id}/report` — Human-readable HTML approval report.
- `GET /api/incidents/{id}/trace` — Exportable audit trace JSON (`?download=1`).
- `POST /api/incidents/{id}/approval` — Submit `APPROVE`, `REJECT`, or `REQUEST_FURTHER_INVESTIGATION`. Blocks `observer`/`agent` roles and any `execute=true` payload with HTTP `403`.
- `POST /api/incidents/{id}/reinvestigate` — Trigger a follow-up read-only investigation when further evidence review is requested.
- `POST /api/incidents/{id}/execute` — Permanently returns HTTP `403` and logs an `EXECUTION_BLOCKED` audit entry.
- `GET /api/audit-logs`, `GET /api/usage`, `GET /api/integrations` — Governance audit feed, usage totals, and connector status.

## 6. Running Tests

```bash
# Backend unit, safety, generalization, persistence, and API approval-gate tests
PYTHONPATH=backend python3 -m pytest backend/tests -v

# Frontend Vitest suite and production build
npm test
npm run build
```

## 7. Competition Deliverables Index

- **JSON Schemas:** [`schemas/incident-bundle.schema.json`](schemas/incident-bundle.schema.json), [`schemas/approval-package.schema.json`](schemas/approval-package.schema.json)
- **Sample Incident Input Bundles (12 telemetry-only bundles):** [`incident-bundles/`](incident-bundles/)
- **Exported Approval Packages (JSON, Markdown, HTML):** [`output/approval-packages/`](output/approval-packages/)
- **Exported Investigation Traces:** [`output/traces/`](output/traces/)
- **Technical Design Document (<= 4 pages):** [`docs/design.md`](docs/design.md)
- **Live Demo Script & Judge Walkthrough:** [`docs/DEMO.md`](docs/DEMO.md)
- **Usage Declaration:** [`USAGE.md`](USAGE.md)
- **Dashboard Screenshots:** [`docs/screenshots/`](docs/screenshots/)

## 8. Known Limitations

- Bundled practice scenarios use synthetic telemetry marked `DEMO`; live GitHub, GCP, Instana, and Prometheus connectors are read-only and remain unverified without external account credentials.
- Confidence scores and failure probability bands are deterministic/heuristic and are not statistically calibrated against historical production incident outcome datasets.
- The investigation agent cannot inspect infrastructure, repositories, or databases for which read-only telemetry or artifact snapshots were not supplied.
- Remediation patches are advisory previews generated from observed configuration/code artifacts and require human engineering review before manual application outside TraceRoot AI.
