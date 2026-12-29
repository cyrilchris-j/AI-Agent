# TraceRoot AI — Approval Package (inc-fba7ef051cf9)

- **Generated At:** 2026-12-28T17:41:23.707512Z
- **Severity:** HIGH | **Outcome:** incident | **Failure Class:** `application_code`
- **Execution Status:** `NOT_EXECUTED` (Read-only advisor — no changes applied)
- **Approval Status:** `PENDING`

## 1. Incident Summary & Root Cause Diagnosis
**Summary:** HTTP 500 error spike in event-api caused by unhandled NoneType conversion after commit f4b82e1. (component: event-api, outcome: incident)

**Root Cause:** Application-code defect on event-api. Unhandled exception in src/handlers/ingest.py:48: TypeError: int() argument must be a string, a bytes-like object or a real number, not 'NoneType' [ev-411a4cc28d] Related snapshot: Line 48 casts payload.get('retry_limit') directly with int() without handling None. [ev-45c837b3e4]
**Confidence:** 70/100 (medium)

### Supporting evidence
ev-411a4cc28d, ev-25980905ee, ev-45c837b3e4, ev-5a780d5dd0
### Contradictory evidence
None recorded
### Causal chain
- Signal at event-api: HTTP 500 error spike in event-api caused by unhandled NoneType conversion after commit f4b82e1.
- [ev-45c837b3e4] 2026-12-19T11:46:00Z · event-api · Line 48 casts payload.get('retry_limit') directly with int() without handling None.
- [ev-5a780d5dd0] 2026-12-19T11:46:00Z · event-api · Code revision f4b82e1 ('parse optional retry_limit') was deployed at 11:46Z shortly before first observed exception at 11:50Z.
- [ev-411a4cc28d] 2026-12-19T11:50:00Z · event-api · Unhandled exception in src/handlers/ingest.py:48: TypeError: int() argument must be a string, a bytes-like object or a real number, not 'NoneType'
- [ev-25980905ee] 2026-12-19T11:56:00Z · event-api · Error rate jumped from 0.1% to 14.2% after revision f4b82e1 while request volume stayed steady at 420 rps.
### Evidence register
- ev-411a4cc28d · event-api · logs · 2026-12-19T11:50:00Z · Unhandled exception in src/handlers/ingest.py:48: TypeError: int() argument must be a string, a bytes-like object or a real number, not 'NoneType'
- ev-25980905ee · event-api · metrics · 2026-12-19T11:56:00Z · {'summary': 'Error rate jumped from 0.1% to 14.2% after revision f4b82e1 while request volume stayed steady at 420 rps.', 'name': 'http_500_rate', 'value': 14.2, 'baseline': 0.1, 'unit': '%'}
- ev-45c837b3e4 · event-api · repository_artifact · 2026-12-19T11:46:00Z · {'summary': "Line 48 casts payload.get('retry_limit') directly with int() without handling None.", 'path': 'src/handlers/ingest.py', 'artifact_type': 'code_snippet', 'current_snippet': 'def parse_event(payload: dict) -> int:\n    return int(payload.get("retry_limit"))', 'previous_snippet': 'def parse_event(payload: dict) -> int:\n    return int(payload.get("retry_limit") or 3)', 'commit_sha': 'f4b82e1'}
- ev-5a780d5dd0 · event-api · history · 2026-12-19T11:46:00Z · Code revision f4b82e1 ('parse optional retry_limit') was deployed at 11:46Z shortly before first observed exception at 11:50Z.
- ev-cd4f617f06 · api-gateway · dependency · 2026-12-19T11:50:00Z · {'summary': 'api-gateway routes /v1/events POST traffic to event-api', 'source': 'api-gateway', 'target': 'event-api', 'relationship': 'upstream ingress'}
### Confidence Justification
- 4 supporting record(s); mean evidence-strength rating 0.77.
- 1 independent source cluster(s) corroborate the claim.
- Evidence consistency is 100%; 0 contradictory record(s).
- Synthetic bundle evidence caps confidence at 70; live telemetry corroboration is absent.

### Affected Components
- `event-api`

### Hypotheses Evaluated
- **[SUPPORTED]** Application-code defect affecting event-api — Supported by 3 domain-aligned record(s) (domain score 19.5).
- **[REJECTED]** Transient telemetry spike or false alarm without sustained service degradation — Rejected: 2 corroborated error/anomaly record(s) contradict a transient false alarm.
- **[REJECTED]** Recent runtime configuration or infrastructure resource modification — Rejected: retrieved logs, metrics, and change artifacts do not implicate this failure domain.

### Missing Evidence & Limitations
- Live telemetry (website URL probe or live service logs) was not supplied; only synthetic bundle records were used.

## 2. Recommended Remediation (UNEXECUTED)
**Action:** Patch the unhandled exception in src/handlers/ingest.py (or roll back revision f4b82e1).
**Affected Files / Services:** event-api, src/handlers/ingest.py
**Current Observed State:**
```
def parse_event(payload: dict) -> int:
    return int(payload.get("retry_limit"))
```
**Proposed State:**
```
def parse_event(payload: dict) -> int:
    return int(payload.get("retry_limit") or 3)
```
**Proposed Patch (NOT APPLIED):**
```diff
--- a/src/handlers/ingest.py
+++ b/src/handlers/ingest.py
@@ -1,2 +1,2 @@
 def parse_event(payload: dict) -> int:
-    return int(payload.get("retry_limit"))
+    return int(payload.get("retry_limit") or 3)
```
**Technical Justification:** Application logs pinpoint an unhandled exception in the code path.
**Why Minimal:** Targeted guard resolves the exception without altering public API contracts.
**Alternative Options:**
- Roll back deployment f4b82e1 and re-verify in staging.
- Add strict request schema validation returning HTTP 400 for malformed payloads.

## 3. Risk & Impact Assessment
- **Risk Level:** Medium
- **Failure Probability:** Low to medium (qualitative estimate)
- **Possible Downtime:** Brief rolling restart window possible if runtime config/code reload is applied by operator; exact duration unavailable without deployment orchestration telemetry.
- **Data Loss / Integrity Risks:** Low direct data-loss risk; verify in-flight request draining during any operator restart.
- **Security Implications:** No credential elevation proposed; maintain existing secret redaction and least-privilege access.
**Operational Impact:**
- Primary affected service: event-api.
- Blast radius scope: 1 upstream of event-api, 0 downstream of event-api. 1 show abnormal evidence. 0 potentially affected..
- Recommended change target(s): event-api, src/handlers/ingest.py.
**Business Impact:**
- Unavailable from technical telemetry — confirm business criticality, SLA penalty, and user exposure with service owner.
**Preconditions & Assumptions:**
- Remediation will be reviewed and manually executed by an authorized engineer outside TraceRoot AI.
- Staging/canary verification will precede production rollout where applicable.
- Verify the simulated findings with production telemetry before planning a change.

## 4. Validation Plan (Proposed — Read-Only)
**Expected Result:** event-api error rate returns to baseline and normal processing resumes without regressions.
**Pre-Remediation Checks:**
- Capture read-only snapshot of current configuration/version for event-api, src/handlers/ingest.py.
- Verify read-only baseline metrics and error logs for event-api immediately prior to change.
**Health Checks & Metrics to Monitor:**
- Verify event-api readiness and liveness health endpoints return HTTP 200 OK.
- Confirm downstream dependent services report healthy intake.
- Error rate (HTTP 4xx/5xx or failed job count)
- Throughput / successful records per minute
- p95 latency and resource utilization (memory/connections)
**Acceptance Criteria:**
- Error rate returns within 2x baseline for >= 15 consecutive minutes.
- Zero new data-quality or schema contract rejections.

## 5. Rollback Plan (Proposed)
**Previous Version / Config:** def parse_event(payload: dict) -> int:
    return int(payload.get("retry_limit") or 3)
**Trigger Conditions:**
- Error rate on event-api increases or fails to recover within 10 minutes of change.
- New regressions appear in downstream consumers or resource exhaustion recurs.
**Rollback Steps:**
1. Restore previous configuration or code revision for event-api, src/handlers/ingest.py.
1. Perform controlled reload/rollout if required by deployment target.
1. Pause replay/backfill tasks until baseline stability is confirmed.
**Rollback Risks:**
- Reverting may re-expose the original failure mode until an alternate fix is prepared.
- Partial batches processed during the change window may require idempotency checks.

---
_Generated by TraceRoot AI Level 2. Remediation execution is strictly disabled at code, tool, and API boundaries._
