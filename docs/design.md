# TraceRoot AI — Level 2 Technical Design Document

*(Maximum 4-page concise architecture & governance specification for SHAASTRA 2027 Self-Healing Platform Hackathon)*

## 1. System Overview & Library Attribution

**TraceRoot AI** is an autonomous, strictly read-only **Incident Intelligence and Safe Remediation Recommendation Platform** converting abnormal operational signals into evidence-grounded root-cause diagnoses, risk/validation/rollback assessments, and schema-validated human approval packages. Its design enforces one non-negotiable invariant: **TraceRoot AI is an advisor, never an operator** — `execution_status` remains permanently locked to `"NOT_EXECUTED"`.

**Architecture & Stack Attribution:**
- **Original Hackathon Contributions:** 13-node LangGraph investigation orchestrator, named adaptive read-only tool dispatcher, dependency blast-radius mapper, alert deduplication/correlation engine, generic zero-hardcoding patch/SQL/schema diff engine, SSRF-protected live website probe adapter, Pydantic/JSON-Schema security guardrails, 12 synthetic telemetry bundles, CLI evaluation runner, and 10-page React operational console.
- **Open-Source Infrastructure Libraries:** FastAPI (`0.115.12`), LangGraph (`0.4.3`), Pydantic (`2.11.4`), SQLAlchemy (`2.0.41`), HTTPX (`0.28.1`), React/TypeScript/Vite, and optional REST inference via Google Gemini, Groq, and OpenAI (with full local offline deterministic fallback).

## 2. Agentic Workflow & Orchestration

Every investigation executes a typed **LangGraph state machine** (`backend/app/workflow.py`) strictly decoupled from expected answers:

1. **Observe & Ingest (`ingest_signal`)**: Validates inputs via Pydantic, strips any accidental answer keys (`strip_answer_keys()`), scans for prompt injection (`<UNTRUSTED_*>` containment), masks secrets via regex (`redact()`), computes an integrity SHA-256 checksum, and runs alert deduplication/correlation.
2. **Detect & Hypothesize (`detect_anomaly` → `generate_hypotheses`)**: Extracts preliminary symptoms, generates ranked candidate failure hypotheses (domain hypotheses + transient false-alarm hypothesis + optional LLM-proposed hypotheses).
3. **Adaptive Read-Only Retrieval Loop (`plan_investigation` → `collect_evidence` → `correlate_evidence` → `trace_dependencies` → `evaluate_hypotheses`)**:
   - **Pass 1 (Triage):** `plan_investigation` queues telemetry tools (`inspect_logs`, `query_alerts_and_metrics`, and telemetry `inspect_execution_history` / `inspect_dependencies` or `probe_live_endpoint` when applicable).
   - **Correlate & Blast Radius:** Updates failure-domain scores, classifies genuine incident vs `false_alarm` vs `uncertain`, builds upstream/downstream dependency graphs, and computes confidence scores.
   - **Adaptive Loop 2 (`router`):** If hypotheses require repository, configuration, change-history, or dependency verification (or initial evidence is empty), `evaluate_hypotheses` dynamically queues `inspect_execution_history`, `inspect_dependencies`, and `inspect_configs_and_code` within hard execution bounds (`MAX_TOOL_CALLS=10`, `MAX_INVESTIGATION_LOOPS=2`, `MAX_INVESTIGATION_SECONDS=60`).
4. **Diagnose & Recommend (`diagnose_root_cause` → `recommend_remediation`)**: Validates every cited evidence ID (`validate_evidence_references()`), synthesizes causal timelines and minimal diffs grounded purely in retrieved artifacts.
5. **Assess & Gate (`assess_risk` → `plan_validation_rollback` → `generate_approval_package`)**: Evaluates operational/data/security/business risk (explicitly listing unavailable data), generates read-only validation and rollback steps, validates JSON output against `schemas/approval-package.schema.json`, and pauses at the Human Approval Gate (`PENDING`, `NOT_EXECUTED`).

## 3. Investigation Framework & Failure-Class Coverage

The framework separates telemetry inputs cleanly from diagnostic logic across **nine operational failure classes** plus three triage boundary cases:
- **Pipeline / Data Classes:** `data_pipeline`, `schema_contract`, `sql_transformation`, `data_quality`.
- **Cloud, Auth, Infra & Code Classes:** `gcp_service`, `service_degradation`, `auth_connectivity`, `infrastructure_config`, `api_dependency`, `application_code`.
- **Edge Conditions:** `false_alarm` (self-healed spike or healthy live probe), `uncertain` (insufficient isolated telemetry), and `conflicting` (real worker errors alongside passing health probes, applying explicit confidence penalties).

Reproducible evaluation runs identically via Web UI, REST API, or CLI (`PYTHONPATH=backend python3 -m app.cli --bundle <file.json> --out <dir>`).

## 4. Data Sources & Read-Only Tool Integrations

- **Local Bundle Adapter (`LocalBundleAdapter`)**: Exposes read-only views partitioned by tool role (`inspect_logs`, `query_alerts_and_metrics`, `inspect_execution_history`, `inspect_dependencies`, `inspect_configs_and_code`), deduplicated by `content_hash` and timestamped into UTC ISO-8601.
- **Live Website Probe (`UrlProbeAdapter`)**: Performs read-only HTTP GET inspection for user-provided public URLs, enforcing DNS resolution against private/loopback/link-local/metadata IP ranges (SSRF protection) and grounding remediation purely in observed HTTP status codes (`200`, `401/403`, `404`, `429`, `5xx`), headers, and pasted raw logs without leaking synthetic demos.

## 5. Correlation, Confidence & Dynamic Patch Generation

- **Alert Correlation (`deduplicate_alerts`):** Groups alerts by fingerprint and dependency graph connectivity into `duplicate_alert_storm`, `correlated_multi_symptom`, or `independent_failures_detected`.
- **Zero-Hardcoding Synthesis:** Remediation generators (`backend/app/investigator.py`) inspect observed artifacts via structure-aware parsers rather than literal incident strings:
  - *JSON Schema Contracts:* Merges incompatible producer/consumer keys dynamically (`prev_type|curr_type_coercible`).
  - *SQL Queries:* Parses `SELECT` vs `GROUP BY` columns dynamically to append ungrouped non-aggregated columns.
  - *Config & Rate Limits:* Scales `read_timeout_seconds`, `acquire_timeout_ms`, `max_retries`, and `backoff_ms` via bounded regex transformations and diffs `current_snippet` vs `previous_snippet`.
- **Evidence Grounding:** Synthetic evidence caps confidence at `70/100`; contradictory healthy probes trigger an explicit 8-point penalty per contradiction and record disambiguation gaps in `missing_information`.

## 6. Mechanism for Adding New Failure Classes

Extending TraceRoot AI to an unseen failure domain requires zero changes to LangGraph core orchestration:
1. **Add Scoring Rule:** Register a weighted keyword and `source_type` signature in `DOMAIN_RULES` (`backend/app/investigator.py`).
2. **Add Optional Domain Remediation/Risk Hook:** Add domain-specific risk nuance in `build_risk_assessment()` or artifact parser in `build_remediation_recommendation()`.
3. **Supply Telemetry Bundle:** Add a JSON bundle conforming to `schemas/incident-bundle.schema.json` (no expected-answer fields). Unknown domains automatically fall through the evidence-grounded generic diagnostic pipeline.

## 7. Security Controls & Operational Guardrails

- **Code-Enforced Non-Execution:** `assert_read_only()` rejects `write`, `update`, `delete`, `restart`, `redeploy`, `commit`, and `change_permissions`. `assert_no_execution_allowed()` blocks execution flags (`execute`, `apply`, `auto_remediate`, `deploy`). Database persistence and `POST /api/incidents/{id}/execute` (HTTP `403`) enforce `execution_status == "NOT_EXECUTED"`.
- **Approval Gate RBAC & Audit Trail:** `authorize_approval_action()` blocks `observer`, `viewer`, `agent`, `ai`, and `bot` roles, optional bearer token enforcement (`APPROVAL_API_TOKEN`), and logs all decisions and blocked attempts to `AuditLogRow`.
- **Untrusted Data & Secret Isolation:** Secret patterns (`Bearer`, `sk-...`, `AIza...`, `gsk_...`, emails, SSNs, phones) are redacted prior to LLM calls and DB writes; retrieved telemetry is wrapped inside `<UNTRUSTED_*>` tags; LLM outputs are pruned to strictly existing `evidence_id` references.

## 8. Technical Limitations & Assumptions

- **Telemetry Scope:** Built-in scenarios rely on synthetic JSON bundles rather than live cloud/GitHub write connectors; live analysis uses HTTP GET probes and pasted logs.
- **Heuristic Risk & Offline Fallback:** Probability ranges are uncalibrated heuristics when business impact metadata is absent; offline deterministic mode yields conservative capped confidence (`<= 70`).
- **Adversarial & Auth Scope:** Prompt-injection detection uses regex defense-in-depth alongside schema/tool isolation; single-secret `APPROVAL_API_TOKEN` assumes external reverse-proxy identity for production multi-tenant deployments.
