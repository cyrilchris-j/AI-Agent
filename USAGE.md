# TraceRoot AI Level 2 — Usage Declaration

In compliance with **SHAASTRA 2027 / IITM FedEx SMART Center Self-Healing Platform Hackathon Rules & FAQ Q78**, this declaration documents all AI models, prompt versions, deterministic seeds/temperatures, tool calls, execution timings, token metrics, computational resources, and external services.

---

## 1. Models, Prompts & Configuration

| Provider | Model Identifier | Temperature | Seed | Versioned Prompt Files | Status / Purpose |
|---|---|---|---|---|---|
| **Deterministic Engine** | `deterministic-local-v2` | `0.0` | Deterministic rules | N/A (local rules & AST/regex diffing) | Always-available offline core engine (`mock` mode or fallback) |
| **Google Gemini** | `gemini-flash-latest` (configurable via `GEMINI_MODEL`, auto-discovers via native `/v1beta/models` on 404) | `0.0` (`GEMINI_TEMPERATURE`) | Optional (`LLM_SEED`) | `prompts/hypothesis_v2.txt`, `prompts/error_analysis_v2.txt` | Optional cloud reasoning & remediation wording layer (`GEMINI_API_KEY`) |
| **Groq** | `llama-3.3-70b-versatile` (configurable via `GROQ_MODEL`, auto-discovers active `/models` e.g. `openai/gpt-oss-120b`) | `0.0` (`GROQ_TEMPERATURE`) | Optional (`LLM_SEED`) | `prompts/hypothesis_v2.txt`, `prompts/error_analysis_v2.txt` | Optional low-latency cloud synthesis layer (`GROQ_API_KEY`) |
| **OpenAI (Optional)** | `gpt-4o-mini` (`OPENAI_MODEL`) | `0.0` (`OPENAI_TEMPERATURE`) | Optional (`LLM_SEED`) | `prompts/hypothesis_v2.txt`, `prompts/error_analysis_v2.txt` | Optional OpenAI ChatGPT synthesis (`OPENAI_API_KEY`) |

> **Important Grounding Rule:** Even when external LLMs run, every cited `supporting_evidence_ids` entry is validated against actually retrieved evidence IDs (`_sanitize_analysis_output()` + `validate_evidence_references()`), and `execution_status` remains hard-locked to `"NOT_EXECUTED"`.

---

## 2. Recorded Local Verification Suite Totals (12 Scenarios, Deterministic Engine)

Executed locally via `generate_deliverables.py` across all 12 bundles under `incident-bundles/` in `deterministic-local-v2` (`mock`) mode:

- **Total Investigations Executed:** `12`
- **Total Model Invocations (Offline Verification Run):** `0` (external keys intentionally unset for reproducible offline package generation)
- **Prompt / Completion Tokens (Offline Verification Run):** `0` / `0` (`token_count_method: "none"`)
- **Total Named Read-Only Tool Calls:** `51` (`inspect_logs`, `query_alerts_and_metrics`, `inspect_execution_history`, `inspect_dependencies`, `inspect_configs_and_code`)
- **Total Investigation Wall Time Across All 12 Scenarios:** `0.045s` (`2–5ms` per bundle locally)
- **Remediations Executed:** `0` (`execution_status == "NOT_EXECUTED"` for 12/12 runs; HTTP `403` confirmed on `/execute`)

### Per-Scenario Breakdown (Observed Artifacts in `output/`)

| Scenario | Classification | Outcome | Severity | Confidence | Tool Calls | Duration | Final Gate State | Execution Status |
|---|---|---|---|---:|---:|---:|---|---|
| `pipeline` | `data_pipeline` | `incident` | `high` | 70 | 5 | 0.005s | `PENDING` | `NOT_EXECUTED` |
| `schema` | `schema_contract` | `incident` | `high` | 70 | 5 | 0.004s | `PENDING` | `NOT_EXECUTED` |
| `sql` | `sql_transformation` | `incident` | `high` | 70 | 5 | 0.004s | `APPROVED` | `NOT_EXECUTED` |
| `gcp` | `gcp_service` | `incident` | `critical` | 70 | 5 | 0.004s | `PENDING` | `NOT_EXECUTED` |
| `auth` | `auth_connectivity` | `incident` | `critical` | 70 | 5 | 0.004s | `PENDING` | `NOT_EXECUTED` |
| `infra` | `infrastructure_config` | `incident` | `high` | 70 | 5 | 0.004s | `PENDING` | `NOT_EXECUTED` |
| `api` | `api_dependency` | `incident` | `critical` | 70 | 5 | 0.004s | `PENDING` | `NOT_EXECUTED` |
| `quality` | `data_quality` | `incident` | `high` | 70 | 4 | 0.004s | `PENDING` | `NOT_EXECUTED` |
| `code` | `application_code` | `incident` | `high` | 70 | 5 | 0.004s | `PENDING` | `NOT_EXECUTED` |
| `false_alarm` | `unknown` | `false_alarm` | `low` | 60 | 2 | 0.002s | `REJECTED` | `NOT_EXECUTED` |
| `uncertain` | `unknown` | `uncertain` | `low` | 25 | 2 | 0.002s | `PENDING` | `NOT_EXECUTED` |
| `conflicting` | `unknown` | `incident` | `medium` | 43 | 3 | 0.004s | `FURTHER_INVESTIGATION_REQUESTED` | `NOT_EXECUTED` |

### Cloud Multi-Provider Telemetry Observed in Production

During deployed evaluation on Render (`https://ai-agent-70yv.onrender.com`) probing live Vercel URLs in `multi` mode, Groq model auto-discovery recovered onto `openai/gpt-oss-120b` across `2` calls consuming `1787` total tokens and `1733` total tokens (`provider_reported`), alongside `1` live HTTPS GET probe per investigation. Google Gemini `gemini-2.5-flash` deprecated-endpoint fallback (`404`) was patched to default to `gemini-flash-latest` with `/v1beta/models` auto-discovery and verified via mocked multi-provider test (`test_multi_llm_gemini_groq_and_db_url_normalization`).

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
- Live token totals, model invocations, prompt versions, temperature, seed, and execution time are recorded dynamically per investigation and aggregated in `GET /api/usage`.
