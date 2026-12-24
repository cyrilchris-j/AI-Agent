# TraceRoot AI

TraceRoot AI is a Level 1 incident intelligence platform for **Observe → Detect → Investigate → Diagnose**. It retrieves evidence from configured sources, produces an evidence-backed diagnosis, and stops at human review. All source adapters expose retrieval operations only. There are no remediation, service restart, repository write, deployment, or investigated-system database mutation tools.

## Start locally

One-command Docker Compose (PostgreSQL included):

```sh
cp .env.example .env
docker compose up --build
```

Open http://localhost:8000 for the dashboard and http://localhost:8000/docs for OpenAPI. Docker Compose runs without a `.env`; copy the example when supplying configuration. Set `INSTALL_WATSONX=true` before building if the watsonx provider is required.

Development mode uses Python 3.11+ and Node 22+:

```sh
python -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --reload --port 8000
```

In another terminal run `npm install && npm run dev`, then open http://localhost:5173. Local development falls back to SQLite if `DATABASE_URL` is unset.

## Implemented features

- FastAPI, Pydantic v2, SQLAlchemy persistence, validated JSON and HTML reports.
- Compiled LangGraph state machine: ingest, detect, classify, generate hypotheses, plan, collect, correlate, trace dependencies, evaluate, diagnose and export. A bounded conditional route limits retrieval loops.
- Explainable confidence uses 35% evidence strength, 25% supporting-record coverage, 25% independent live-source corroboration and 15% consistency, minus eight points per contradiction. Synthetic-only evidence is capped at 70. The backend computes the score and never trusts an LLM confidence value.
- Reusable playbooks and synthetic bundles for nine failure domains, false alarms, insufficient evidence, and unknown signals.
- Evidence provenance, event/retrieval timestamps, SHA-256 hashes, secret masking, prompt-injection flags, source-call audit trace and backend reference validation.
- Read-only local bundle, GitHub commit history, Google Cloud Logging and Instana service retrieval adapters. External sources are independently optional. Missing configuration is reported as unavailable.
- Provider abstraction with deterministic mock. Optional IBM watsonx.ai SDK can propose hypotheses. Deterministic diagnosis remains available; no LLM output authorizes source calls or determines confidence.
- Responsive dashboard: overview, incident explorer/detail, timeline, evidence explorer, dependency map, investigation trace, scenario lab and settings.

## Configuration

Copy `.env.example` to `.env`. Never commit credentials or put secrets in frontend environment variables. Use least-privilege credentials. GitHub also needs `GITHUB_REPOSITORY=owner/repo`. GCP logging needs its official client and credentials. Instana uses a fixed service retrieval endpoint. No adapter accepts arbitrary URLs, shell commands, or model-generated SQL.

| Variables | Purpose |
|---|---|
| `WATSONX_API_KEY`, `WATSONX_URL`, `WATSONX_PROJECT_ID`, `WATSONX_MODEL_ID` | Operator-supplied watsonx.ai SDK configuration; install the optional SDK with `pip install -r backend/requirements-watsonx.txt` |
| `LLM_PROVIDER` | `mock` by default or `watsonx` |
| `INSTALL_WATSONX` | Set `true` to install the optional SDK layer in the Docker image |
| `GITHUB_TOKEN`, `GITHUB_REPOSITORY` | Read-only commit history |
| `GCP_PROJECT_ID`, `GOOGLE_APPLICATION_CREDENTIALS` | Cloud Logging |
| `INSTANA_BASE_URL`, `INSTANA_API_TOKEN` | Instana service observations |
| `DATABASE_URL` | TraceRoot report storage; SQLite locally, PostgreSQL in Compose |
| `MAX_TOOL_CALLS`, `MAX_INVESTIGATION_LOOPS`, `MAX_INVESTIGATION_SECONDS` | Server-side investigation budgets |

## Architecture

```mermaid
flowchart LR
  UI[React dashboard] --> API[FastAPI + Pydantic]
  API --> DB[(SQLAlchemy: PostgreSQL / SQLite)]
  API --> G[LangGraph bounded workflow]
  G --> S[Redaction, injection scan, read-only gate]
  G --> P[Provider abstraction: mock / watsonx SDK]
  G --> L[Local synthetic bundle]
  G --> GH[GitHub read-only]
  G --> GC[Google Cloud Logging read-only]
  G --> I[Instana read-only]
  G --> R[Validated JSON and HTML report]
```

## API

- `GET /api/health`, `/api/scenarios`, `/api/incidents`, `/api/integrations`
- `POST /api/investigations` with `{ "scenario_id": "pipeline" }` or `{ "signal": {...} }`
- `GET /api/incidents/{incident_id}` returns the validated JSON result
- `GET /api/incidents/{incident_id}/report` returns HTML for the same report data

FastAPI interactive documentation is at `/docs`.

Sample bundle, diagnosis JSON, evidence output, HTML report, and audit trace are checked in under [`examples/`](examples/). The report view includes the diagnosis, confidence reasons, hypotheses, evidence, dependency map, timeline, safety and usage fields from the stored JSON package.

## Tests and build

```sh
cd backend && PYTHONPATH=. pytest -q
cd .. && npm test && npm run build
```

Tests exercise all scenario templates, evidence reference integrity, generic fallback, redaction, injection detection, and prohibited operation rejection. External integrations require valid user credentials and have not been live-verified.

## Provider and usage declaration template

| Field | Declaration |
|---|---|
| Provider | mock or configured watsonx.ai |
| Model/version | `WATSONX_MODEL_ID` supplied by operator; otherwise `deterministic-local-v1` |
| Prompt/template version | `traceroot-playbook-v1` |
| Seed | Local mode deterministic; declare provider seed when supported |
| Prompt/completion tokens | 0 in mock mode; approximate character-based estimate in watsonx mode |
| Tool calls | Retrieval invocation count |
| External services | List services actually queried for the run |
| Data mode | `demo` for synthetic fixtures, `live` for submitted signals |

## Hackathon design note

TraceRoot evaluates an abnormal signal, classifies a supported failure domain, performs bounded read-only retrieval and timestamp/resource correlation, and returns evidence-linked diagnosis claims with missing information and confidence reasons. Independent adapters degrade gracefully, and local synthetic fixtures demonstrate the full workflow without cloud credentials. Each run has an auditable trace and a validated report. The system stops for human review.

Backend controls include fixed source operations, untrusted-data redaction and injection scanning, evidence ID validation, deterministic confidence assessment, and call/loop budgets. No change is applied to any investigated system.

## Known limitations

- Local playbook records are synthetic; they are marked as demo evidence.
- External connectors are optional and have not been verified against account credentials. GCP currently retrieves Cloud Logging only (not Cloud Monitoring or BigQuery metadata). Instana retrieves service observations only (not traces/metrics).
- watsonx can generate candidate hypotheses when configured; diagnosis and confidence remain deterministic and do not delegate root-cause claims to the model.
- Dependency display only includes relationships actually returned by a source. Most bundled scenarios have no multi-hop graph.
- SQLAlchemy stores TraceRoot's own reports. There is no investigated-database adapter.
- HTML is the human-readable export; JSON is available through the incident API.
