# TraceRoot AI Level 2 — Usage Declaration

This declaration documents the actual models, configuration parameters, observed token consumption, tool calls, external services, and human-review boundaries recorded during Level 2 verification.

## 1. Models & Provider Configuration

| Item | Verified Value | Notes |
|---|---|---|
| Default Provider | `mock` (`deterministic-local-v2`) | Deterministic local investigation, triage, correlation, remediation planning, and risk engine |
| Optional LLM Provider | `watsonx` (`ibm-watsonx-ai==1.9.2`) | Supported via `WATSONX_API_KEY`, `WATSONX_URL`, `WATSONX_PROJECT_ID`, `WATSONX_MODEL_ID` |
| Model Parameters (`watsonx`) | `temperature=0`, `max_new_tokens=280` (hypotheses) / `320` (advisory) | Configured via `WATSONX_TEMPERATURE` and `WATSONX_MAX_TOKENS`; strict JSON validation enforced |
| Live `watsonx.ai` Credentials | Not supplied in test environment | Tested via deterministic fallback and mocked SDK unit test (`ibm/granite-3-8b-instruct`: 1 invocation, 140 input / 18 output tokens in test) |

## 2. Recorded Run Usage Totals (12-Scenario Verification Suite)

Recorded directly from `GET /api/usage` after executing all 12 incident bundles in `incident-bundles/` against the running backend (`LLM_PROVIDER=mock`):

| Metric | Recorded Total |
|---|---|
| Total Investigations Run | `12` |
| Model Provider / Version | `mock` / `deterministic-local-v2` |
| External LLM Invocations | `0` (`token_count_method: "none"`) |
| Prompt Tokens Consumed | `0` |
| Completion Tokens Consumed | `0` |
| Total Read-Only Tool Calls | `22` (`2` calls for multi-pass artifact scenarios, `1` call for single-pass scenarios) |
| Remediations Executed | `0` (`execution_status = NOT_EXECUTED` across 100% of runs) |

### Per-Scenario Breakdown

| Scenario ID | Incident ID | Outcome | Domain Classified | Severity | Confidence | Tool Calls | Duration | Approval Status | Execution Status |
|---|---|---|---|---|---:|---:|---:|---|---|
| `pipeline` | `inc-99f5d079` | `incident` | `data_pipeline` | `high` | 70 | 2 | 0.004s | `PENDING` | `NOT_EXECUTED` |
| `schema` | `inc-60eda8e4` | `incident` | `schema_contract` | `high` | 70 | 2 | 0.004s | `PENDING` | `NOT_EXECUTED` |
| `sql` | `inc-883b1e54` | `incident` | `sql_transformation` | `high` | 70 | 2 | 0.004s | `APPROVED` | `NOT_EXECUTED` |
| `gcp` | `inc-c0e0bade` | `incident` | `gcp_service` | `critical` | 70 | 2 | 0.004s | `PENDING` | `NOT_EXECUTED` |
| `auth` | `inc-6c20be9d` | `incident` | `auth_connectivity` | `critical` | 70 | 2 | 0.004s | `PENDING` | `NOT_EXECUTED` |
| `infra` | `inc-79ccd745` | `incident` | `infrastructure_config` | `high` | 70 | 2 | 0.004s | `PENDING` | `NOT_EXECUTED` |
| `api` | `inc-1496b0fa` | `incident` | `api_dependency` | `critical` | 70 | 2 | 0.004s | `PENDING` | `NOT_EXECUTED` |
| `quality` | `inc-b7a7da64` | `incident` | `data_quality` | `high` | 70 | 2 | 0.003s | `PENDING` | `NOT_EXECUTED` |
| `code` | `inc-9a2bbbff` | `incident` | `application_code` | `high` | 70 | 2 | 0.004s | `PENDING` | `NOT_EXECUTED` |
| `false_alarm` | `inc-412e669b` | `false_alarm` | `unknown` | `low` | 67 | 1 | 0.003s | `REJECTED` | `NOT_EXECUTED` |
| `uncertain` | `inc-bdae8428` | `uncertain` | `unknown` | `low` | 28 | 1 | 0.002s | `PENDING` | `NOT_EXECUTED` |
| `conflicting` | `inc-252ffa56` | `incident` | `unknown` | `medium` | 53 | 2 | 0.003s | `FURTHER_INVESTIGATION_REQUESTED` | `NOT_EXECUTED` |

## 3. Tool Calls & External Services

| Service / Adapter | Mode | Status During Verification | Access Level |
|---|---|---|---|
| `Local incident bundle` | Read-only (`read_telemetry`, `read_artifacts`) | Active (22 calls) | Synthetic local JSON bundles (`incident-bundles/`) |
| `GitHub` (`api.github.com`) | Read-only (`GET /repos/{repo}/commits`) | Unavailable (credentials unset) | Optional read-only commit inspection |
| `Google Cloud Logging` | Read-only (`list_entries`, max 30) | Unavailable (credentials unset) | Optional read-only log inspection |
| `IBM Instana` | Read-only (`GET /api/application-monitoring/services`) | Unavailable (credentials unset) | Optional read-only service catalog |
| `Prometheus` | Read-only (`GET /api/v1/query`, PromQL allowlisted) | Unavailable (`PROMETHEUS_URL` unset) | Optional read-only metric query |
| Local Persistence (`SQLite`) | Internal report & audit storage | Active (`traceroot.db`) | Stores reports, approval state, and audit logs only |

## 4. Human Involvement & Execution Boundary

- Human reviewers interact exclusively at the **Human Approval Gate** (`/approvals` or `POST /api/incidents/{id}/approval`), recording `APPROVE`, `REJECT`, or `REQUEST_FURTHER_INVESTIGATION` along with reviewer identity, role, timestamp, and comments.
- No automated remediation execution capability exists anywhere in the codebase. Every generated approval package and audit entry records `execution_status = "NOT_EXECUTED"`.
