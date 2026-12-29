# TraceRoot AI Level 2 — Usage Declaration

In compliance with **SHAASTRA 2027 / IITM FedEx SMART Center Self-Healing Platform Hackathon Rules & FAQ Q78**, this declaration documents all AI models, prompt versions, deterministic seeds/temperatures, tool calls, execution timings, token metrics, computational resources, and external services.

---

## 1. Models, Prompts & Configuration

| Provider | Model Identifier | Temperature | Seed | Versioned Prompt Files | Status / Purpose |
|---|---|---|---|---|---|
| **Deterministic Engine** | `deterministic-local-v2` | `0.0` | Deterministic rules | N/A (local rules and text-based diffs) | Always-available offline core engine (`mock` mode or fallback) |
| **Google Gemini** | `gemini-flash-latest` (configurable via `GEMINI_MODEL`, auto-discovers via native `/v1beta/models` on 404) | `0.0` (`GEMINI_TEMPERATURE`) | Not sent | `prompts/hypothesis_v2.txt`, `prompts/error_analysis_v2.txt` | Optional cloud reasoning & remediation wording layer (`GEMINI_API_KEY`) |
| **Groq** | `llama-3.3-70b-versatile` (configurable via `GROQ_MODEL`, auto-discovers active `/models` e.g. `openai/gpt-oss-120b`) | `0.0` (`GROQ_TEMPERATURE`) | Optional (`LLM_SEED`) | `prompts/hypothesis_v2.txt`, `prompts/error_analysis_v2.txt` | Optional low-latency cloud synthesis layer (`GROQ_API_KEY`) |
| **OpenAI (Optional)** | `gpt-4o-mini` (`OPENAI_MODEL`) | `0.0` (`OPENAI_TEMPERATURE`) | Optional (`LLM_SEED`) | `prompts/hypothesis_v2.txt`, `prompts/error_analysis_v2.txt` | Optional OpenAI ChatGPT synthesis (`OPENAI_API_KEY`) |

> **Important Grounding Rule:** Even when external LLMs run, every cited `supporting_evidence_ids` entry is validated against actually retrieved evidence IDs (`_sanitize_analysis_output()` + `validate_evidence_references()`), and `execution_status` remains hard-locked to `"NOT_EXECUTED"`.

---

## 2. Recorded offline evaluation

[Measured results](output/results.md) and [machine-readable usage](output/usage.json) cover the 12 synthetic bundles and one dispatch platform investigation. The exported run used the local engine. All 13 packages were pending and recorded `NOT_EXECUTED`.

| Measurement | Total |
|---|---:|
| Investigations | 13 |
| Read-only tool calls | 54 |
| Model calls, tokens and external requests | 0 |
| Wall time | 0.10283 s |
| Process CPU time | 0.09594 s |
| Peak process memory | 84.55 MiB |
| Changes applied | 0 |

Run `python3 scripts/generate_deliverables.py` from the project root to regenerate the offline reports. Timing, record identifiers and memory use will vary.

### Cloud usage

The offline figures exclude hosted runs. For a live demonstration, save the individual package and trace for every run. The `usage.model_attempts` array records each attempted model, phase, temperature, seed, HTTP status or transport failure, and any returned model ID and token counts. Failed attempts count as calls. Discovery requests count toward external requests. An HTTP success can still produce unusable advice if the model omits valid evidence references. Check `usage.provider_runs` and `usage.provider_errors` alongside the attempts.

`GET /api/usage` aggregates the current database, including earlier runs. Capture the totals before and after a controlled demonstration, or sum the exported packages for the selected incident IDs. Keep this separate from the offline evaluation. A configured key alone does not establish a successful model call.

---

### Hosted dispatch test on build 0ca37f6

A single synthetic signal produced a pending review package in 14.23264 seconds of backend time. Five read-only tools retrieved 12 records. Process CPU time was 0.31439 seconds and peak process memory was 114.3 MiB. There were 12 external requests, including 9 chat attempts and 3 model discovery requests. No changes were applied.

| Provider | Observed model responses | Prompt tokens | Completion tokens |
|---|---|---:|---:|
| Groq | `llama-3.3-70b-versatile` returned 404. `openai/gpt-oss-20b` returned 200 for both phases. | 2,299 | 780 |
| Gemini | `gemini-2.5-flash` and `gemini-2.5-flash-lite` returned 404. `gemini-flash-latest` returned 503. | Unreported | Unreported |

The two successful responses reported 3,079 tokens in total. Both providers used temperature 0, no seed and the v2 prompts. The hosted run identified a SQL compilation error at the upstream job. A model alternative incorrectly described the faulty revision as a previous restore target. The corrective release filters rollback suggestions from model actions and prioritizes newer Flash text models from discovery. The original run predates those changes.

---

## 3. Computational Resources, Tools & External Services

- **Computational Utilization**: CPU-only execution (`Python 3.9.6` local macOS / `Python 3.12-slim` Docker on Render 0.5 vCPU, 512 MB RAM); no GPU required. Database storage via SQLite or PostgreSQL (`traceroot.db`).
- **Read-Only Agent Tools** (`backend/app/workflow.py`, `backend/app/adapters.py`):
  - `inspect_logs` (application, query, pipeline, cloud logs)
  - `query_alerts_and_metrics` (metrics, pipeline runs, data-quality reports, health probes)
  - `inspect_execution_history` (job run & git/change history)
  - `inspect_dependencies` (service map edges & blast radius)
  - `inspect_configs_and_code` (YAML/Terraform/JSON schema/SQL/code snapshots)
  - `probe_live_endpoint` (`UrlProbeAdapter`: read-only SSRF-protected public HTTP GET checks)
- **External Services**:
  - `generativelanguage.googleapis.com` (Google Gemini REST, optional)
  - `api.groq.com` (Groq REST, optional)
  - `api.openai.com` (OpenAI REST, optional)
  - Public HTTPS endpoints explicitly submitted by users for read-only health inspection (private/loopback/link-local CIDRs blocked).

---

## 4. Human Involvement & Attribution

- Human engineers trigger investigations and make final decisions (`APPROVE`, `REJECT`, `REQUEST_FURTHER_INVESTIGATION`) at the Approval Gate, and manually carry out any approved remediation outside TraceRoot AI.
- TraceRoot implements the investigation graph, source adapters, evidence scoring, proposal generation and approval workflow. LangGraph provides orchestration. FastAPI, Pydantic, JSON Schema, SQLAlchemy and HTTPX support the backend. React, React Router, React Flow, Recharts, Lucide, Tailwind and Vite support the dashboard. Dependency versions are in `backend/requirements.txt` and `package-lock.json`.
