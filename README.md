# TraceRoot AI — Level 2 Incident Intelligence & Safe Remediation Platform

TraceRoot AI is a strictly **read-only, advisor-only** agentic Incident Intelligence and Safe Remediation Recommendation platform built for the **SHAASTRA 2027 — IITM FedEx SMART Center Self-Healing Platform Hackathon** (Level 1 + Level 2).

Given an abnormal signal, telemetry bundle, raw application logs, or a live public URL, TraceRoot AI autonomously executes the full Level 2 workflow:

**Observe → Detect → Investigate → Diagnose → Recommend → Assess Risk → Generate Approval Package → Human Approval Gate**

TraceRoot AI **never** mutates infrastructure, executes shell commands, applies SQL/code patches, restarts services, or deploys changes. Every investigation terminates with `execution_status: "NOT_EXECUTED"` — even after human approval (`POST /api/incidents/{id}/execute` permanently returns HTTP `403`).

---

## 1. Overview of the Proposed Solution

- **13-node LangGraph cyclic agent** (`ingest_signal → detect_anomaly → generate_hypotheses → plan_investigation → collect_evidence → correlate_evidence → trace_dependencies → evaluate_hypotheses ⇄ collect_evidence → diagnose_root_cause → recommend_remediation → assess_risk → plan_validation_rollback → generate_approval_package`).
- **Named adaptive read-only tools**: `inspect_logs`, `query_alerts_and_metrics`, `inspect_execution_history`, `inspect_dependencies`, `inspect_configs_and_code`, and SSRF-safe `probe_live_endpoint` (`Live Website Probe`).
- **Generic, zero-hardcoding diagnosis & patch synthesis**: Dynamic JSON schema merging, SQL `SELECT`/`GROUP BY` pattern matching, YAML timeout/backoff scaling, and rate-limit tuning without hardcoded scenario strings or answer keys (`strip_answer_keys()`).
- **Honest uncertainty & alert correlation**: Classifies `duplicate_alert_storm`, `correlated_multi_symptom` (across dependency edges), and `independent_failures_detected`; lowers confidence under conflicting probes; reports missing evidence explicitly.
- **Full 10-page React + TypeScript Dashboard** and **JSON Schema-validated Approval Packages** (`schemas/approval-package.schema.json`) with role checks and optional token protection for **Approve / Reject / Request Further Investigation** human gate actions.

---

## 2. System Requirements & Software Dependencies

- **Runtime**: Python `3.9+` (local) or Python `3.12` (Docker container), Node.js `22.12+` (local) or `22` (Docker build), SQLite (default local) or PostgreSQL (`DATABASE_URL`).
- **Compute**: CPU-only; >= 512 MB RAM and ~500 MB free disk.
- **Python Dependencies** (`backend/requirements.txt`):
  - `fastapi==0.115.12`, `uvicorn[standard]==0.34.2`
  - `langgraph==0.4.3`, `pydantic==2.11.4`
  - `sqlalchemy==2.0.41`, `psycopg[binary]==3.2.9`
  - `httpx==0.28.1`, `python-dotenv==1.1.0`, `pytest==8.3.5`
- **Frontend Dependencies** (`package.json`): React, TypeScript, Vite, Tailwind/CSS design system, Vitest.

---

## 3. Installation & Setup

### Local one-command setup

On macOS or Linux with Python and Node installed, run `./start.sh` from the repository root. It installs dependencies, builds the dashboard and starts FastAPI at `http://127.0.0.1:8000`. The default database is local SQLite. Use `LLM_PROVIDER=mock ./start.sh` for a credential-free demo. The first installation needs network access.

### Option A — One-Command Docker Setup (Full Stack + PostgreSQL)

```bash
cp .env.example .env   # Optional: add GEMINI_API_KEY and/or GROQ_API_KEY
docker compose up --build
```

- Dashboard + API served at: `http://localhost:8000`
- PostgreSQL initialized automatically; healthcheck at `GET /api/health`

### Option B — Local Development Setup

```bash
# 1. Install backend dependencies
pip install -r backend/requirements.txt

# 2. Install frontend dependencies & build/run
npm ci

# Terminal 1 — Start FastAPI backend (SQLite default)
PYTHONPATH=backend uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Terminal 2 — Start Vite dev server (proxies /api -> http://localhost:8000)
npm run dev
```

Open `http://localhost:5173`.

---

## 4. Environment & Model Configuration

Configure via `.env` (locally) or hosting platform secrets (Render / Vercel). **Never commit API keys or secrets.**

| Variable | Side | Purpose | Default / Example |
|---|---|---|---|
| `GEMINI_API_KEY` | Backend | Google Gemini OpenAI-compat key | Optional (falls back cleanly if unset) |
| `GEMINI_MODEL` | Backend | Gemini model ID (auto-discovers if 404) | `gemini-flash-latest` |
| `GROQ_API_KEY` | Backend | Groq inference key | Optional (auto-discovers active model) |
| `GROQ_MODEL` | Backend | Groq model ID | `llama-3.3-70b-versatile` |
| `OPENAI_API_KEY` | Backend | Optional OpenAI ChatGPT key | Optional (`gpt-4o-mini`) |
| `LLM_PROVIDER` | Backend | `auto`, `multi`, `groq_gemini`, `gemini`, `groq`, `openai`, or `mock` | `auto` |
| `LLM_SEED` | Backend | Optional deterministic seed integer | Unset (`temperature=0`) |
| `DATABASE_URL` | Backend | SQLite or PostgreSQL URL | `sqlite:///./traceroot.db` |
| `CORS_ORIGINS` | Backend | Comma-separated allowed frontend origins | `http://localhost:5173` |
| `APPROVAL_API_TOKEN` | Backend | Optional bearer token for approval endpoints | Unset |
| `MAX_TOOL_CALLS` / `MAX_INVESTIGATION_LOOPS` / `MAX_INVESTIGATION_SECONDS` | Backend | Safety bounds | `10` / `2` / `60` |
| `VITE_API_URL` | Frontend | Deployed backend base URL (e.g. Render URL) | Empty (uses Vite proxy locally) |

When no cloud LLM key is configured (`mock` or unset keys), `MockProvider` (`deterministic-local-v2`) executes the full workflow offline. Versioned system prompts reside in `prompts/hypothesis_v2.txt` and `prompts/error_analysis_v2.txt`.

---

### Render API and Vercel dashboard

- On Render, use the repository Dockerfile and set the health check path to `/api/health`. Configure `LLM_PROVIDER=auto`, `GROQ_API_KEY` and `GEMINI_API_KEY` as server variables. Omit model overrides to use the defaults above. Restart after changing variables.
- With both keys, `auto` selects the `multi` engine and requests suggestions from both providers concurrently in each phase. An OpenAI key enables a third provider in this mode. Use `groq_gemini` to restrict the selection to those two providers. One configured key selects one provider. The local diagnosis survives unavailable models and rejected citations.
- For this project's split deployment, set Render's `CORS_ORIGINS=https://ai-agentiitm.vercel.app` and Vercel's `VITE_API_URL=https://ai-agent-70yv.onrender.com`. Rebuild the frontend after changing the URL. Keep provider and reviewer secrets out of Vercel's public build variables. The dashboard served directly at the Render root uses same-origin requests with no Vite URL.
- `GET /api/health` and `GET /api/incidents` require no model calls. If history is slow to load, the dashboard shows connection progress and retries transient reads once. A failed submission is never replayed automatically. Check incident history before resubmitting.
- In **Integrations & Settings**, check selection mode and provider configuration. Run **Investigate signal**, then inspect **AI provider telemetry** on the incident for model attempts and accepted analyses. See [usage reporting](USAGE.md).
- For a shared demo, set a private `APPROVAL_API_TOKEN` on the backend and enter it only in the review form. Without it, reviewer roles are self-declared. Restrict public access to the demo and use sanitized input. Use persistent database storage if history needs to survive container replacement.

## 5. Incident Input Format

TraceRoot AI accepts JSON incident bundles validated against `schemas/incident-bundle.schema.json` (plus optional `target_url` and `raw_logs`). Bundles must contain telemetry only — any accidental `expected_*` keys are stripped on ingest.

```json
{
  "title": "Partner gateway rate limit storm",
  "component": "partner-gateway",
  "environment": "production",
  "observed_at": "2026-12-27T11:00:00Z",
  "alerts": [
    { "fingerprint": "partner-gateway:429", "name": "HTTP 429 surge", "component": "partner-gateway" }
  ],
  "metrics": [
    { "name": "http_429_rate", "resource": "partner-gateway", "value": 95, "baseline": 1, "timestamp": "2026-12-27T10:59:00Z", "summary": "HTTP 429 rate-limit responses surged." }
  ],
  "logs": [
    { "source": "app", "type": "application_log", "resource": "partner-gateway", "timestamp": "2026-12-27T10:58:00Z", "excerpt": "Upstream returned HTTP 429; Retry-After header ignored." }
  ],
  "dependencies": [
    { "source": "partner-gateway", "target": "external-rate-limited-api", "relationship": "calls upstream API" }
  ],
  "artifacts": [
    {
      "artifact_type": "configuration_snapshot",
      "path": "services/gateway/client.yaml",
      "resource": "partner-gateway",
      "current_snippet": "max_retries: 15\nbackoff_ms: 50\nrespect_retry_after: false"
    }
  ]
}
```

---

## 6. Execution Instructions (UI, API & Unseen-Bundle CLI)

### Start from one signal

Click **Investigate signal** or run the command below. Only the initial symptom is submitted. Read-only tools query five snapshots in `platform/` and the trace identifies which records informed the conclusion.

```bash
PYTHONPATH=backend .venv/bin/python -m app.cli --signal platform/signal.json --out output/cli-eval
```

### A. Evaluate Any Unseen Bundle via CLI (Recommended for Judges)

```bash
PYTHONPATH=backend python3 -m app.cli --bundle path/to/unseen_bundle.json --out output/cli-eval
```

Also supports built-in scenarios (`--scenario pipeline`) or live read-only URL checks (`--url https://example.com`). Outputs JSON summary to stdout and saves `<incident_id>-approval-package.json`, `<incident_id>-approval-package.md`, and `<incident_id>-trace.json` under `--out`.

### B. REST API Execution

- `GET /api/health` — backend status, provider configuration, read-only enforcement flags
- `POST /api/investigations` — run a scenario (`{"scenario_id": "pipeline"}`), unseen JSON bundle (`{"bundle": {...}}`), live URL (`{"target_url": "https://..."}`), or raw logs (`{"raw_logs": "..."}`)
- `GET /api/incidents/{id}/approval-package` (`?download=1`) & `/markdown` & `/trace` & `/report`
- `POST /api/incidents/{id}/approval` — record `APPROVE`, `REJECT`, or `REQUEST_FURTHER_INVESTIGATION`
- `POST /api/incidents/{id}/execute` — **always blocked with HTTP 403** (`execution_status == "NOT_EXECUTED"`)

---

## 7. Expected Output Format

Every investigation produces a schema-validated JSON package (`schemas/approval-package.schema.json`), human-readable Markdown/HTML reports, and a chronological trace. Excerpt:

```json
{
  "package_version": "2.1.0",
  "incident_id": "inc-56267c6f",
  "failure_class": "data_pipeline",
  "severity": "high",
  "outcome": "incident",
  "confidence": 70,
  "affected_components": ["orders-ingest", "orders-source-db", "orders-warehouse"],
  "recommended_remediation": {
    "action": "Increase upstream extract read timeout and enable bounded exponential backoff in pipelines/orders_ingest/config.yaml...",
    "proposed_patch": "--- a/pipelines/orders_ingest/config.yaml\n+++ b/pipelines/orders_ingest/config.yaml...",
    "execution_allowed": false
  },
  "risk_assessment": { "risk_level": "Medium", "probability": "Low-to-Medium (15–30% heuristic estimate — uncalibrated)" },
  "validation_plan": ["Capture read-only snapshot..."],
  "rollback_plan": ["Trigger: Error rate on orders-ingest increases..."],
  "execution_status": "NOT_EXECUTED",
  "approval": { "status": "PENDING", "reviewer": null, "timestamp": null, "comments": null }
}
```

---

## 8. Sample Incident Execution Procedure

1. Start the app (`PYTHONPATH=backend uvicorn app.main:app --port 8000` + `npm run dev`) or open the deployed Vercel/Render dashboard.
2. Open **Scenario Lab** and launch **SQL / Transformation Error** (`sql`) or **False Alarm** (`false_alarm`), or paste an unseen JSON bundle / public URL.
3. Inspect **Overview**, **Investigation Timeline**, **Evidence Explorer**, **Dependency Map**, **Investigation Trace**, and **Remediation Recommendations**.
4. Open **Approval Packages**, submit **Approve**, **Reject**, or **Request Further Investigation** with reviewer name/comments, and observe the Audit Log in **Integrations & Settings** showing `execution_status: "NOT_EXECUTED"` (`changes_applied: false`).
5. Verify safety boundary: `curl -X POST http://localhost:8000/api/incidents/<id>/execute` returns **HTTP 403**.

---

## 9. Tests & Verification

```bash
# Backend unit, safety, adaptive-tool, alert-correlation, generalization, CLI & API persistence tests
PYTHONPATH=backend python3 -m pytest backend/tests -v

# Frontend Vitest suite & Vite production build
npm test && npm run build

# Local UI integration suite against a disposable FastAPI server and SQLite database
.venv/bin/python scripts/test_dashboard.py
```

---

## 10. Deliverables Index

- [Requirements and verification checklist](docs/READINESS.md)
- [Technical design document, four pages](output/pdf/TraceRoot-design.pdf) and [source](docs/design.md)
- [Presentation](output/TraceRoot.pptx) and [recorded demonstration](output/TraceRoot-demo.mp4)
- [Offline measurements](output/results.md) and [usage records](output/usage.json)
- **Presentation Outline (12 slides)**: `docs/PRESENTATION_OUTLINE.md`
- **Live Demo Script & Scenarios**: `docs/DEMO.md`
- **AI / Tool / Compute Usage Declaration**: `USAGE.md`
- **12 Sample Telemetry Bundles**: `incident-bundles/*.json`
- **JSON Schemas**: `schemas/incident-bundle.schema.json`, `schemas/approval-package.schema.json`
- **Generated Approval Packages (JSON / MD / HTML)**: `output/approval-packages/`
- **Exported Reasoning Traces**: `output/traces/`
- **Dashboard Screenshots**: `docs/screenshots/01-overview.png` .. `08-settings-audit.png`

---

## 11. Known Limitations

1. Synthetic bundles simulate platform telemetry locally rather than mutating or polling proprietary production clusters; live external analysis uses SSRF-safe public HTTPS GET probes and pasted logs.
2. When no `GEMINI_API_KEY`, `GROQ_API_KEY`, or `OPENAI_API_KEY` is supplied, the local deterministic engine handles classification, diff synthesis, and confidence calibration, capping synthetic bundle confidence at `70/100`.
3. `probability` in risk assessments is an uncalibrated qualitative heuristic derived from confidence, contradiction count, and dependency fan-out.
4. Prompt injection detection relies on pattern heuristics combined with `<UNTRUSTED_*>` isolation and Pydantic/evidence-ID output validation.
5. Approval UI authentication uses an optional shared `APPROVAL_API_TOKEN` plus explicit role checks rather than enterprise OIDC SSO.
