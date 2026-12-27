# TraceRoot AI — Hackathon Presentation Outline (Level 1 + Level 2)

Covers all 12 topics required by FAQ Q66 plus Level 2 remediation, risk, and human approval gate extensions.

## Slide 1 — Understanding of the Problem Statement
- Modern data platforms chain pipelines, ingestion services, SQL transformations, cloud infra, and client APIs.
- Manual on-call triage across fragmented logs, metrics, repos, and alerts increases MTTR, while unchecked auto-remediation risks cascading outages.
- Objective: Autonomous read-only diagnosis, evidence-grounded remediation recommendations, and a strict human-in-the-loop approval boundary.

## Slide 2 — Proposed Solution & Technical Approach
- **TraceRoot AI (Level 2):** Advisor-only SRE agent implementing `Observe → Detect → Investigate → Diagnose → Recommend → Assess Risk → Generate Approval Package → Human Approval Gate`.
- Zero auto-execution invariant: `execution_status == "NOT_EXECUTED"` guaranteed by schema, database, and HTTP 403 block.

## Slide 3 — Overall System Architecture
- **Frontend:** React + TypeScript + Vite 10-page operational console (Vercel).
- **Backend API & State Machine:** FastAPI + LangGraph 13-node agent + SQLAlchemy SQLite/PostgreSQL persistence (Render Docker / Docker Compose).
- **AI Layer:** Multi-LLM synthesis (`Google Gemini`, `Groq`, optional `OpenAI`) backed by `deterministic-local-v2` offline engine with versioned prompts (`prompts/`).

## Slide 4 — Agentic Architecture & Orchestration
- Stateful cyclic LangGraph workflow with budget caps (`MAX_TOOL_CALLS=10`, `MAX_INVESTIGATION_LOOPS=2`, `MAX_INVESTIGATION_SECONDS=60`).
- Pass 1 triage (`inspect_logs`, `query_alerts_and_metrics`) followed by hypothesis-driven Pass 2 adaptive tools (`inspect_execution_history`, `inspect_dependencies`, `inspect_configs_and_code`).

## Slide 5 — Data Platform & Incident Environment
- 12 telemetry-only incident bundles (`incident-bundles/*.json`) spanning 9 failure classes plus `false_alarm`, `uncertain` (sparse metrics), and `conflicting` (worker errors vs healthy probe).
- CLI evaluator (`python3 -m app.cli --bundle ...`) & REST API support unseen judge bundles and live public URL HTTP GET inspection.

## Slide 6 — Data Sources & Signal Ingestion Mechanisms
- Strict separation between generator data and agent inputs (`strip_answer_keys()`).
- Read-only `LocalBundleAdapter` (5 named tools), SSRF-safe `UrlProbeAdapter`, pasted raw server logs, SHA-256 bundle checksum, and alert correlation (`duplicate_alert_storm`, `correlated_multi_symptom`, `independent_failures_detected`).

## Slide 7 — Incident Detection & Investigation Workflow
- Anomaly triage classifies `incident`, `false_alarm`, or `uncertain` before deep artifact retrieval.
- Every step emits an auditable `TraceEvent` recording tool accessed, operation, confidence deltas, hypotheses updated, and missing evidence.

## Slide 8 — Root Cause Analysis Methodology
- Multi-hypothesis scoring (`supported`, `rejected`, `unresolved`) weighted by source reliability and cross-component dependency fan-out.
- Dynamic zero-hardcoding patch synthesizers (JSON schema union, SQL `SELECT`/`GROUP BY` reconciliation, YAML timeout/rate-limit scaling, unified code diffs).

## Slide 9 — Demonstrated Incident Scenarios & Live Results
- Live walkthrough of end-to-end runs across 5+ classes (`pipeline`, `schema`, `sql`, `auth`, `api`, `false_alarm`, `conflicting`) + unseen modified bundles + live public HTTPS probe (`HTTP 200` / `404` / `503`).
- Remediation proposals include risk assessment, validation checks, and rollback triggers.

## Slide 10 — Evidence Grounding & Confidence Assessment
- `validate_evidence_references()` rejects any unretrieved or fabricated `evidence_id`.
- Confidence score (`0–100`) accounts for source diversity, evidence strength, synthetic caps (`<= 70`), and an explicit penalty (`-8/contradiction`) for conflicting probes.

## Slide 11 — Security Mechanisms & Operational Safeguards
- Read-only tool guards (`assert_read_only`), non-execution API locks (`POST /execute -> 403`), approval RBAC (`observer`/`agent` rejected), regex secret redaction, `<UNTRUSTED_*>` prompt-injection isolation, SSRF private-IP blocking, and immutable `AuditLogRow`.

## Slide 12 — Technical Limitations & Future Extensions
- Current limitations: uncalibrated qualitative risk probability, simulated local bundle telemetry alongside live URL GET probing, heuristic injection detection, single-token approval auth.
- Extensions: read-only OIDC cloud audit connectors, canary dry-run simulator sandbox, and calibrated historical risk scoring.
