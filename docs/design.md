# TraceRoot AI — Level 2 Technical Design Document

## 1. System Overview & Architectural Principles

TraceRoot AI is a read-only incident intelligence and remediation advisory platform covering the complete Level 2 lifecycle: **Observe → Detect → Investigate → Diagnose → Recommend → Assess Risk → Generate Approval Package → Human Approval Gate**. The design enforces three core invariants: (1) **Zero autonomous execution** — the platform contains no execution engine, shell runner, SQL mutator, or deployment tool; (2) **Strict separation of failure generation and investigation** — synthetic bundles in `incident-bundles/` contain raw telemetry only (alerts, metrics, logs, events, dependencies, code/config artifacts) with zero answer keys or expected classifications; and (3) **Evidence-grounded traceability** — every claim references retrieved `evidence_id` values validated within the current run.

```mermaid
flowchart TB
  UI[React 19 + TypeScript Dashboard] --> API[FastAPI API + Role/Token Authz]
  API --> DB[(SQLAlchemy Store: Incidents + Audit Log)]
  API --> GRAPH[LangGraph 13-Node State Graph]
  GRAPH --> INGEST[1. Ingest, Deduplicate, Redact & Strip Labels]
  INGEST --> DETECT[2. Initial Triage & Hypothesis Opening]
  DETECT --> RETRIEVE[3. Bounded Read-Only Loop: Telemetry -> Artifacts]
  RETRIEVE --> CORRELATE[4. Domain Scoring, Dependency Graph & Hypothesis Eval]
  CORRELATE --> DIAG[5. Root-Cause Diagnosis & Calibrated Confidence]
  DIAG --> PLAN[6. Remediation, Risk/Impact, Validation & Rollback]
  PLAN --> PKG[7. JSON / MD / HTML Approval Package]
  PKG --> GATE[8. Human Approval Gate: NOT_EXECUTED]
```

## 2. Stack & Data Persistence

- **Frontend:** React 19, Vite, TypeScript, Tailwind CSS, Recharts (activity & domain charts), and React Flow (upstream/affected/downstream blast-radius graph).
- **Backend:** Python with FastAPI, Pydantic v2 (`ApprovalPackage`, `IncidentBundle`, `RemediationRecommendation`, `RiskAssessment`), and a compiled LangGraph `StateGraph`.
- **Persistence:** SQLAlchemy manages two tables (`incidents` and append-only `audit_logs`) using SQLite locally (`traceroot.db`) or PostgreSQL 16 via Docker Compose, with automatic schema migration for existing Level 1 databases.

## 3. Autonomous Investigation & Planning Pipeline

1. **Ingest & Deduplication (`ingest_signal`):** Validates `Signal` or `IncidentBundle`, normalizes timestamps to UTC, runs `strip_answer_keys()` to prevent ground-truth leakage, scans all inputs for prompt injection, redacts credentials/PII, computes SHA-256 bundle checksums, and deduplicates alerts by fingerprint `(component, alert/metric)`.
2. **Bounded Two-Pass Read-Only Retrieval (`plan_investigation` → `collect_evidence` → `evaluate_hypotheses`):** Pass 1 queries primary telemetry (`logs`, `metrics`, `pipeline_run`, `health_check`, plus optional configured GitHub, GCP Logging, Instana, and Prometheus read-only adapters). When open hypotheses warrant deeper inspection and budgets permit (`MAX_TOOL_CALLS=10`, `MAX_INVESTIGATION_LOOPS=2`, `MAX_INVESTIGATION_SECONDS=60`), the conditional router triggers Pass 2 (`stage="artifacts"`) to retrieve source code snippets, SQL transformations, schema contracts, configuration diffs, and dependency edges.
3. **Autonomous Triage, Domain Classification & Hypothesis Evaluation (`correlate_evidence`, `trace_dependencies`):** Rather than reading hidden labels, `investigator.py` scores evidence across 9 failure classes (`data_pipeline`, `schema_contract`, `sql_transformation`, `gcp_service` / `service_degradation`, `auth_connectivity`, `infrastructure_config`, `api_dependency`, `data_quality`, `application_code`), checks baseline recovery vs. concurrent health probes to detect false alarms, detects sparse single-sample telemetry (`uncertain`), and isolates contradicting observations. Every hypothesis transitions explicitly to `supported`, `rejected`, or `unresolved` with supporting/contradicting `evidence_id` links and logged confidence deltas.
4. **Diagnosis & Confidence Scoring (`diagnose_root_cause`):** Computes a conservative deterministic score: `35%` mean source-type reliability + `25%` supporting coverage (up to 3 records) + `25%` independent live corroboration + `15%` consistency, minus `8` points per contradiction, capped at `70` when all evidence is synthetic (`28` for sparse uncertain signals, `15` for zero evidence). `validate_evidence_references()` rejects any ungrounded ID.
5. **Remediation, Risk, Validation & Rollback (`recommend_remediation` → `assess_risk` → `plan_validation_rollback`):** Extracts observed artifact paths and snippets (`previous_snippet` / `current_snippet`) to synthesize minimal targeted patches (unified diffs where safe, or read-only diagnostic actions for `false_alarm` / `uncertain` / `conflicting`), avoiding blind mutations. Risk assessment derives `Low`/`Medium`/`High`/`Critical` risk, qualitative uncalibrated failure probability, downtime, data-integrity, security, and business-impact entries while explicitly labeling missing telemetry. Validation and rollback sections provide proposed read-only checks, metrics, log conditions, restore targets, and trigger conditions.

## 4. Extending TraceRoot AI with a New Failure Class

Adding a new failure class requires changes in three modular locations without modifying graph orchestration:
1. **Domain identifier & rules:** Add the domain key to `FailureDomain` in `backend/app/models.py` and register weighted keywords and `source_types` in `DOMAIN_RULES` inside `backend/app/investigator.py`.
2. **Advisory template:** Add a minimal remediation/diff mapping branch in `build_remediation_recommendation()` inside `backend/app/investigator.py` using extracted artifact snippets.
3. **Sample telemetry & tests:** Drop a raw telemetry bundle into `incident-bundles/`, register its catalog mapping in `backend/app/scenarios.py`, and add a generalization assertion in `backend/tests/test_workflow.py`.

## 5. Read-Only Tools, Guardrails & Human Approval Gate

- **Tool & Adapter Guardrails:** Every adapter inherits `SourceAdapter`, enforces `assert_read_only()` (`read`, `list`, `query_readonly`, `fetch`, `search`, `inspect`), uses fixed HTTPS endpoints (`GitHub`, `Instana`, `Prometheus` with PromQL character allowlisting, official `google-cloud-logging` client), and never exposes shell, write-SQL, git-push, or restart primitives.
- **Untrusted Evidence & Redaction:** Retrieved text is scrubbed via regex/key redaction (`redact()`) before persistence and wrapped in `<UNTRUSTED_*>` XML delimiters when sent to optional IBM `watsonx.ai` inference; detected prompt injections set `prompt_injection_detected=true` without altering workflow execution.
- **Approval Gate Authorization & Non-Execution:** `POST /api/incidents/{id}/approval` validates `ApprovalActionRequest` (`APPROVE`, `REJECT`, `REQUEST_FURTHER_INVESTIGATION`), blocks `observer`/`viewer`/`agent` roles via `authorize_approval_action()`, enforces `APPROVAL_API_TOKEN` when configured, rejects any truthy `execute`/`apply` flag via `assert_no_execution_allowed()` (HTTP `403`), and records `execution_status="NOT_EXECUTED"` in both `ApprovalPackage` and `audit_logs`. Calling `POST /api/incidents/{id}/execute` always returns HTTP `403` and writes an `EXECUTION_BLOCKED` audit entry.

## 6. Known Limitations

- **Telemetry completeness:** Diagnosis precision depends on supplied logs, metrics, and artifact snapshots; missing live connectors yield conservative confidence capped at `70` and explicit missing-information lists.
- **Uncalibrated scores:** Confidence scores and qualitative failure probability bands are deterministic heuristics and require empirical calibration against labeled production incident histories before automated SLA gating.
- **Optional external integrations:** GitHub, GCP Logging, Instana, Prometheus, and IBM watsonx.ai adapters degrade safely to unavailable/mock mode when environment credentials are absent; live third-party endpoints were not exercised without account tokens.
- **Single-tenant demo authorization:** Local role checking demonstrates reviewer vs. read-only observer enforcement; production deployments should enable `APPROVAL_API_TOKEN` or integrate upstream SSO/OIDC authentication behind TLS.
