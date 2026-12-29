# TraceRoot AI — Read-Only Incident Intelligence & Safe Remediation Platform

**TraceRoot AI** is an autonomous, strictly **read-only and advisor-only** Incident Intelligence and Safe Remediation Recommendation platform built for the **SHAASTRA 2027 Self-Healing Platform Hackathon** (Level 1 + Level 2).

Given an abnormal operational signal, structured telemetry bundle, raw server logs, or a public HTTP endpoint, TraceRoot AI autonomously executes the full Level 1 and Level 2 workflows:

**Level 1:** `Observe → Detect → Investigate → Diagnose`  
**Level 2:** `Observe → Detect → Investigate → Diagnose → Recommend → Assess Risk → Generate Approval Package → Human Approval Gate`

> **Strict Safety Boundary (`execution_status: "NOT_EXECUTED"`):**  
> TraceRoot AI **never** modifies infrastructure, executes shell commands, applies database/code patches, restarts services, or deploys changes—even after human approval. Every investigation terminates at a Human Approval Gate (`PENDING`), and `POST /api/incidents/{id}/execute` permanently returns **HTTP 403**.

---

## Screenshots

> Add or replace your two dashboard screenshots in `docs/screenshots/` (for example `01-overview.png` and `07-scenario-lab.png`) and keep or update the paths below:

| Overview Dashboard | Scenario Lab & Live Read-Only Analyzer |
|---|---|
| ![TraceRoot AI Overview](docs/screenshots/01-overview.png) | ![TraceRoot AI Scenario Lab](docs/screenshots/07-scenario-lab.png) |

Additional UI captures are available in [docs/screenshots/](docs/screenshots/).

---

## 1. Overview of the Proposed Solution

TraceRoot AI replaces guesswork and brittle error-message chatbots with a bounded, evidence-grounded investigation pipeline:

- **13-Node Cyclic LangGraph Agent (`backend/app/workflow.py`):**
  `ingest_signal → detect_anomaly → generate_hypotheses → plan_investigation → collect_evidence → correlate_evidence → trace_dependencies → evaluate_hypotheses ⇄ collect_evidence → diagnose_root_cause → recommend_remediation → assess_risk → plan_validation_rollback → generate_approval_package`
- **Named Adaptive Read-Only Tools (`backend/app/adapters.py`, `backend/app/workflow.py`):**
  - `inspect_logs` — reads application, SQL query, pipeline, and cloud logs
  - `query_alerts_and_metrics` — inspects metrics, pipeline run states, data-quality reports, and health probes
  - `inspect_execution_history` — examines job runs, git commits, and change events
  - `inspect_dependencies` — maps upstream dependencies and downstream blast radius
  - `inspect_configs_and_code` — inspects YAML/Terraform configs, JSON schemas, SQL queries, and code snapshots
  - `probe_live_endpoint` — performs SSRF-guarded public HTTP `GET` checks (`UrlProbeAdapter`)
- **Zero-Hardcoding Generalization (`backend/app/investigator.py`, `backend/app/scenarios.py`):**
  - `strip_answer_keys()` removes any `expected_*` keys at ingestion so the agent discovers root causes solely from retrieved telemetry.
  - Structure-aware patch synthesizers dynamically compute YAML timeout/backoff/retry fixes, SQL `SELECT` vs `GROUP BY` reconciliation, JSON schema union contracts, and code diffs from retrieved `current_snippet` / `previous_snippet` artifacts.
- **Alert Correlation & Honest Uncertainty:**
  - `deduplicate_alerts()` groups duplicate alerts and separates `duplicate_alert_storm`, `correlated_multi_symptom` (across dependency edges), and `independent_failures_detected`.
  - `validate_evidence_references()` rejects any fabricated or unretrieved `evidence_id`. Sparse or conflicting probes reduce confidence and surface explicit entries under `missing_information`.
- **Level 2 Human Approval Gate & Operational Console (`src/`):**
  - 10-page React + TypeScript console featuring **Overview**, **Incident Explorer**, **Scenario Lab** (including Live URL & Raw Logs analyzer and custom JSON bundle runner), **Investigation Timeline**, **Evidence Explorer**, **Dependency Map** (interactive React Flow graph), **Investigation Trace**, **Remediation Recommendations** (colorized unified diffs, risk/impact, validation & rollback checklists), **Approval Packages** (Approve / Reject / Request Further Investigation + read-only follow-up re-investigation), and **Integrations & Settings** (provider status, usage totals, audit logs).

### Original Contributions vs. Third-Party Libraries (FAQ Q73 Attribution)

- **Original Hackathon Implementation:** 13-node LangGraph workflow (`backend/app/workflow.py`), diagnostic/correlation/diff engine (`backend/app/investigator.py`), read-only tool & SSRF-safe HTTP adapters (`backend/app/adapters.py`), safety/RBAC/schema guards (`backend/app/safety.py`), SQLAlchemy persistence & audit trail (`backend/app/db.py`), CLI runner (`backend/app/cli.py`), FastAPI endpoints & HTML/Markdown exporters (`backend/app/main.py`), 12 telemetry-only bundles (`incident-bundles/`), simulated platform snapshots (`platform/`), JSON schemas (`schemas/`), versioned prompts (`prompts/`), and the React TypeScript UI (`src/`).
- **Open-Source Infrastructure & External Services:** FastAPI, LangGraph, Pydantic, SQLAlchemy, HTTPX, `jsonschema`, Pytest, React, Vite, React Router, Recharts, `@xyflow/react`, Lucide Icons, Tailwind CSS, Vitest, plus optional inference via Google Gemini and Groq REST APIs.

---

## 2. System Requirements & Software Dependencies

- **Operating System:** macOS, Linux, or Docker container environment
- **Runtime:** Python `3.9+` locally (`3.12-slim` in `Dockerfile`), Node.js `18+` (`22-alpine` in `Dockerfile`)
- **Database:** SQLite (default local `sqlite:///./traceroot.db`) or PostgreSQL `16` (Docker Compose / `DATABASE_URL`)
- **Hardware:** CPU-only; `>= 512 MB` RAM and `~500 MB` free disk space (no GPU required)

### Python Dependencies (`backend/requirements.txt`)
- `fastapi==0.115.12`, `uvicorn[standard]==0.34.2` — REST API & ASGI server
- `langgraph==0.4.3` — cyclic stateful agent orchestration
- `pydantic==2.11.4` — strict typed models & input validation
- `sqlalchemy==2.0.41`, `psycopg[binary]==3.2.9` — SQLite & PostgreSQL persistence
- `httpx==0.28.1` — async/sync HTTP client for SSRF-safe probes & LLM REST calls
- `jsonschema==4.23.0` — Draft 2020-12 schema validation for bundles & approval packages
- `python-dotenv==1.1.0`, `pytest==8.3.5` — environment loading & backend test suite

### Frontend Dependencies (`package.json`)
- `react`, `react-dom`, `react-router-dom`, `recharts`, `@xyflow/react`, `lucide-react`, `tailwindcss`, `vite`, `typescript`, `vitest`, `@testing-library/react`, `@testing-library/jest-dom`, `jsdom`

---

## 3. Installation & Setup

### Option A — One-Command Local Script (`./start.sh`)

```bash
# Builds the frontend, prepares .venv & Python dependencies, and starts FastAPI on port 8000
LLM_PROVIDER=mock ./start.sh
```

Open `http://127.0.0.1:8000`. Omit `LLM_PROVIDER=mock` if you configure cloud LLM keys in `.env`.

### Option B — One-Command Docker Compose (App + PostgreSQL)

```bash
cp .env.example .env   # Optional: add GEMINI_API_KEY and/or GROQ_API_KEY
docker compose up --build
```

- Dashboard & API served at `http://localhost:8000`
- PostgreSQL `16-alpine` initialized automatically; healthcheck at `GET /api/health`

### Option C — Local Development Mode (Separate Backend + Vite Dev Server)

```bash
# 1. Install backend dependencies
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt

# 2. Install frontend dependencies
npm ci

# Terminal 1 — Start FastAPI backend (SQLite default)
PYTHONPATH=backend .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Terminal 2 — Start Vite dev server (proxies /api -> http://127.0.0.1:8000)
npm run dev
```

Open `http://localhost:5173`.

---

## 4. Environment, API & Model Configuration

Copy `.env.example` to `.env` for local runs or inject environment variables in your host (Render / Vercel). **Never commit API keys, tokens, or passwords to the repository.**

| Variable | Side | Purpose | Default / Example |
|---|---|---|---|
| `LLM_PROVIDER` | Backend | `auto`, `multi`, `groq_gemini`, `gemini`, `groq`, or `mock` | `auto` |
| `GEMINI_API_KEY` | Backend | Google Gemini OpenAI-compatible API key (optional) | Unset (falls back cleanly) |
| `GEMINI_MODEL` | Backend | Gemini model ID (auto-discovers `/v1beta/models` on 404) | `gemini-flash-latest` |
| `GEMINI_TEMPERATURE` | Backend | Gemini sampling temperature | `0` |
| `GROQ_API_KEY` | Backend | Groq inference API key (optional) | Unset |
| `GROQ_MODEL` | Backend | Groq model ID (auto-discovers `/models` if unavailable) | `llama-3.3-70b-versatile` |
| `GROQ_TEMPERATURE` | Backend | Groq sampling temperature | `0` |
| `LLM_SEED` | Backend | Optional integer seed for deterministic provider calls | Unset |
| `DATABASE_URL` | Backend | SQLite or PostgreSQL connection URL | `sqlite:///./traceroot.db` |
| `PLATFORM_DIR` | Backend | Directory containing read-only platform JSON snapshots | `platform/` |
| `APPROVAL_API_TOKEN` | Backend | Optional bearer/header token required for approval & re-investigate APIs | Unset (role-checked demo mode) |
| `CORS_ORIGINS` | Backend | Comma-separated allowed frontend origins | `http://localhost:5173` |
| `MAX_TOOL_CALLS` / `MAX_INVESTIGATION_LOOPS` / `MAX_INVESTIGATION_SECONDS` | Backend | Hard investigation execution bounds | `10` / `2` / `60` |
| `VITE_API_URL` | Frontend | Deployed backend base URL (empty uses Vite `/api` proxy locally) | Empty |

- **Offline / Credential-Free Mode:** When no cloud API keys are set (or `LLM_PROVIDER=mock`), `MockProvider` (`deterministic-local-v2`) executes the complete 13-node investigation, diff synthesis, risk assessment, and approval package workflow locally with zero external API calls.
- **Cloud Multi-Provider Mode:** With `GEMINI_API_KEY` and/or `GROQ_API_KEY` configured under `LLM_PROVIDER=auto`, TraceRoot AI queries active providers in parallel using versioned prompts (`prompts/hypothesis_v2.txt` and `prompts/error_analysis_v2.txt`), validates every cited `evidence_id` against retrieved records, and preserves the deterministic diagnosis if an external model fails or times out.
- **Hosted Split Deployment (Render + Vercel):** Set `CORS_ORIGINS=https://<your-vercel-app>.vercel.app` on Render and `VITE_API_URL=https://<your-render-api>.onrender.com` on Vercel; keep all API keys and `APPROVAL_API_TOKEN` exclusively on the backend.

---

## 5. Incident Input Format & Failure Classes Covered

TraceRoot AI validates structured telemetry bundles against [`schemas/incident-bundle.schema.json`](schemas/incident-bundle.schema.json) and also supports single initial signals (`platform/signal.json`), pasted raw logs (`raw_logs`), and public HTTPS URLs (`target_url`). Any `expected_*` fields are stripped upon ingestion.

### Example Incident Bundle (`examples/pipeline-bundle.json` excerpt)

```json
{
  "title": "Orders ingest pipeline stalled at extract stage",
  "component": "orders-ingest",
  "environment": "staging",
  "observed_at": "2026-12-19T12:00:00Z",
  "alerts": [
    {
      "alert_id": "al-pip-101",
      "fingerprint": "orders-ingest:throughput_zero",
      "name": "Pipeline throughput dropped to zero",
      "component": "orders-ingest",
      "timestamp": "2026-12-19T11:52:00Z",
      "message": "orders-ingest throughput=0 rows/min (baseline 1240)"
    }
  ],
  "metrics": [
    {
      "name": "rows_ingested_per_min",
      "resource": "orders-ingest",
      "value": 0,
      "baseline": 1240,
      "timestamp": "2026-12-19T11:52:00Z",
      "summary": "Successful row throughput fell to 0 while queue depth rose to 4820."
    }
  ],
  "logs": [
    {
      "source": "logs",
      "type": "application_log",
      "resource": "orders-ingest",
      "timestamp": "2026-12-19T11:48:00Z",
      "excerpt": "Worker exited after upstream read timeout (15000ms exceeded); stage=extract."
    }
  ],
  "dependencies": [
    {
      "source": "orders-source-db",
      "target": "orders-ingest",
      "relationship": "upstream data source"
    }
  ],
  "artifacts": [
    {
      "artifact_type": "configuration_snapshot",
      "path": "pipelines/orders_ingest/config.yaml",
      "resource": "orders-ingest",
      "current_snippet": "read_timeout_seconds: 15\nbackoff_strategy: none"
    }
  ]
}
```

### Supported Failure Classes & Edge Scenarios (`incident-bundles/*.json` + `platform/`)

| Scenario ID | Input File | Failure Class / Outcome |
|---|---|---|
| `pipeline` | `incident-bundles/pipeline-failure.json` | `data_pipeline` (`incident`) |
| `schema` | `incident-bundles/schema-mismatch.json` | `schema_contract` (`incident`) |
| `sql` | `incident-bundles/sql-error.json` | `sql_transformation` (`incident`) |
| `gcp` | `incident-bundles/service-degradation.json` | `gcp_service` (`incident`) |
| `auth` | `incident-bundles/auth-failure.json` | `auth_connectivity` (`incident`) |
| `infra` | `incident-bundles/infra-config.json` | `infrastructure_config` (`incident`) |
| `api` | `incident-bundles/api-ratelimit.json` | `api_dependency` (`incident`) |
| `quality` | `incident-bundles/data-quality.json` | `data_quality` (`incident`) |
| `code` | `incident-bundles/app-code-defect.json` | `application_code` (`incident`) |
| `false_alarm` | `incident-bundles/false-alarm.json` | `unknown` (`false_alarm`) |
| `uncertain` | `incident-bundles/insufficient-evidence.json` | `unknown` (`uncertain`) |
| `conflicting` | `incident-bundles/conflicting-evidence.json` | `unknown` (`incident` with contradictions) |
| `platform` | `platform/signal.json` + 5 snapshots | `sql_transformation` (`incident`, multi-hop blast radius) |

To add a new failure class without redesigning the workflow (`docs/design.md`), register its scoring weights in `DOMAIN_RULES` inside `backend/app/investigator.py` (and optional artifact diff/risk handling). Unrecognized domains fall back to the generic evidence-grounded diagnostic pipeline.

---

## 6. Execution Instructions (CLI, REST API & Web Dashboard)

### A. Evaluate Any Unseen Bundle or Signal via CLI

```bash
# 1. Single abnormal signal against read-only platform snapshots
LLM_PROVIDER=mock PYTHONPATH=backend .venv/bin/python -m app.cli \
  --signal platform/signal.json --out output/cli-eval

# 2. Any unseen JSON telemetry bundle (for judge evaluation)
PYTHONPATH=backend .venv/bin/python -m app.cli \
  --bundle path/to/unseen_bundle.json --out output/cli-eval

# 3. Built-in scenario or live public HTTPS probe
PYTHONPATH=backend .venv/bin/python -m app.cli --scenario pipeline --out output/cli-eval
PYTHONPATH=backend .venv/bin/python -m app.cli --url https://example.com --out output/cli-eval
```

The CLI prints a structured JSON summary to stdout and writes `<incident_id>-approval-package.json`, `<incident_id>-approval-package.md`, and `<incident_id>-trace.json` under `--out`.

### B. REST API Endpoints (`backend/app/main.py`)

- `GET /api/health` — service status, provider mode, `read_only: true`, `execution_enabled: false`
- `GET /api/scenarios` — lists the 12 synthetic telemetry bundles
- `GET /api/incidents` & `GET /api/incidents/{id}` — list or inspect stored investigations
- `POST /api/investigations` — accepts `{"platform": true, "signal": {...}}`, `{"scenario_id": "..."}`, `{"bundle": {...}}`, `{"target_url": "https://..."}`, or `{"raw_logs": "..."}`
- `GET /api/incidents/{id}/approval-package` (`?download=1`) — schema-validated JSON Approval Package
- `GET /api/incidents/{id}/approval-package/markdown` (`?download=1`) — Markdown approval report
- `GET /api/incidents/{id}/trace` (`?download=1`) — chronological trace & usage export
- `GET /api/incidents/{id}/report` — standalone HTML Level 2 approval report
- `POST /api/incidents/{id}/approval` — record `APPROVE`, `REJECT`, or `REQUEST_FURTHER_INVESTIGATION` (RBAC-checked; rejects `observer`/`agent`/`bot` roles with HTTP `403` and prevents overwriting terminal decisions with HTTP `409`)
- `POST /api/incidents/{id}/reinvestigate` — starts a linked read-only follow-up investigation after `REQUEST_FURTHER_INVESTIGATION`
- `POST /api/incidents/{id}/execute` — **permanently returns HTTP 403** and logs an `EXECUTION_BLOCKED` audit entry
- `GET /api/integrations`, `GET /api/usage`, `GET /api/audit-logs` — provider config, aggregate usage/token metrics, and immutable security audit trail

---

## 7. Expected Output Format

Every investigation produces a schema-validated JSON Approval Package conforming to [`schemas/approval-package.schema.json`](schemas/approval-package.schema.json), along with Markdown, HTML, and JSON Trace exports.

### Approval Package Schema Excerpt (`output/approval-packages/pipeline-approval-package.json`)

```json
{
  "package_version": "2.1.0",
  "incident_id": "inc-ec788d6e5b01",
  "incident_summary": "Scheduled orders ingestion job failed after repeated upstream read timeouts; throughput dropped to zero.",
  "failure_class": "data_pipeline",
  "severity": "high",
  "outcome": "incident",
  "confidence": 70,
  "confidence_band": "medium",
  "affected_components": ["orders-ingest", "orders-source-db", "orders-warehouse"],
  "supporting_evidence_ids": ["ev-48f494c541", "ev-53379fdfb3", "ev-9afe060111", "ev-2bdd4a387b", "ev-ca7dd86c38"],
  "contradicting_evidence_ids": [],
  "recommended_remediation": {
    "recommendation_id": "rem-c8c5297b",
    "action": "Increase upstream extract read timeout and enable bounded exponential backoff in pipelines/orders_ingest/config.yaml, after verifying upstream DB query health.",
    "proposed_patch": "--- a/pipelines/orders_ingest/config.yaml\n+++ b/pipelines/orders_ingest/config.yaml...",
    "execution_allowed": false
  },
  "risk_assessment": {
    "risk_level": "High",
    "probability": "Low to medium (qualitative estimate)"
  },
  "validation_plan": ["Capture read-only snapshot of current configuration/version..."],
  "rollback_plan": ["Trigger: Error rate on orders-ingest increases or fails to recover within 10 minutes of change."],
  "execution_status": "NOT_EXECUTED",
  "approval": {
    "status": "PENDING",
    "reviewer": null,
    "reviewer_role": null,
    "timestamp": null,
    "comments": null
  }
}
```

---

## 8. Sample Incident Execution Procedure & Verification

### End-to-End Walkthrough

1. **Launch TraceRoot AI:** Run `LLM_PROVIDER=mock ./start.sh` and open `http://127.0.0.1:8000` (or run FastAPI + `npm run dev` on `:5173`).
2. **Trigger Autonomous Investigation:** On **Overview**, click **Investigate signal** to analyze the `dispatch-board` freshness alert, or visit **Scenario Lab** to run any of the 12 bundles, submit a custom JSON bundle, or probe a public URL / raw logs.
3. **Inspect Multi-Source Evidence & Trace:** Review **Incident Explorer** (root cause, confidence meter, cited evidence, causal chain, competing hypotheses), **Investigation Timeline**, **Evidence Explorer**, **Dependency Map**, and **Investigation Trace**.
4. **Inspect Remediation, Risk, Validation & Rollback:** Open **Remediation Recommendations** to view the colorized unified diff (`NOT APPLIED`), risk/impact assessment, read-only validation checks, and rollback triggers.
5. **Exercise the Human Approval Gate:** Open **Approval Packages**. Verify that selecting role `Observer (Read-Only · Blocked)` rejects the request with HTTP `403`, then submit **Approve**, **Reject**, or **Request further investigation** as `Lead SRE (Authorized)` (and optionally trigger **Run read-only re-investigation**).
6. **Verify Non-Execution Guarantee:** Confirm `execution_status` remains `NOT_EXECUTED` in the package, check **Integrations & Settings** for audit entries and usage metrics, and verify:
   ```bash
   curl -i -X POST http://127.0.0.1:8000/api/incidents/<incident_id>/execute
   # -> HTTP/1.1 403 Forbidden
   ```

### Automated Test & Verification Suite

```bash
# 1. Backend unit, safety, RBAC, multi-provider & schema tests (29 tests)
PYTHONPATH=backend .venv/bin/python -m pytest backend/tests -v

# 2. Frontend unit tests & TypeScript/Vite production build
npm test && npm run build

# 3. End-to-end UI workflow against a disposable FastAPI + SQLite server
.venv/bin/python scripts/test_dashboard.py

# 4. Regenerate offline evaluation packages & usage summary (output/results.md, output/usage.json)
.venv/bin/python scripts/generate_deliverables.py
```

In the recorded offline benchmark (`output/results.md` / `output/usage.json`), all `13` scenarios (`12` bundles + `platform`) completed in `0.10283s` total wall time across `54` read-only tool calls, `0` model invocations, and `0` changes applied (`NOT_EXECUTED`).

---

## 9. Deliverables Index

- **Readiness & Requirements Mapping:** [`docs/READINESS.md`](docs/READINESS.md)
- **Technical Design Document (<= 4 pages):** [`output/pdf/TraceRoot-design.pdf`](output/pdf/TraceRoot-design.pdf) ([source](docs/design.md))
- **Presentation Deck & Outline:** [`output/TraceRoot.pptx`](output/TraceRoot.pptx), [`docs/PRESENTATION_OUTLINE.md`](docs/PRESENTATION_OUTLINE.md)
- **Recorded Demonstration & Live Script:** [`output/TraceRoot-demo.mp4`](output/TraceRoot-demo.mp4), [`docs/DEMO.md`](docs/DEMO.md)
- **AI / Tool / Compute Usage Declaration:** [`USAGE.md`](USAGE.md), [`output/results.md`](output/results.md), [`output/usage.json`](output/usage.json)
- **Sample Incident Inputs:** [`incident-bundles/`](incident-bundles/) and [`platform/`](platform/)
- **Schemas & Prompts:** [`schemas/incident-bundle.schema.json`](schemas/incident-bundle.schema.json), [`schemas/approval-package.schema.json`](schemas/approval-package.schema.json), [`prompts/`](prompts/)
- **Generated Packages & Traces:** [`output/approval-packages/`](output/approval-packages/), [`output/traces/`](output/traces/)

---

## 10. Known Limitations

1. **Simulated Local Telemetry vs. Live Clusters:** Built-in scenarios and `platform/` snapshots simulate operational telemetry locally rather than polling proprietary cloud production clusters directly; live external checks are scoped to SSRF-guarded public HTTP `GET` probes and pasted raw logs.
2. **Offline Confidence Ceiling:** Without `GEMINI_API_KEY` or `GROQ_API_KEY`, the local deterministic engine handles diagnosis and patch synthesis cleanly while capping synthetic bundle confidence at `70/100`.
3. **Uncalibrated Risk Probability:** Risk `probability` strings represent qualitative heuristics derived from diagnosis confidence, contradicting evidence count, and dependency fan-out rather than historical incident calibration.
4. **Heuristic Prompt-Injection & Secret Detection:** Regex-based masking (`redact()`) and prompt-injection flagging work alongside `<UNTRUSTED_*>` containment and strict evidence-ID output validation, rather than replacing enterprise DLP gateways.
5. **Demo Approval Authentication:** Human gate authorization relies on explicit role enforcement plus an optional shared `APPROVAL_API_TOKEN` rather than full enterprise OIDC/SSO integration.
