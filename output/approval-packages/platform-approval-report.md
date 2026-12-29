# TraceRoot AI — Approval Package (inc-f1f85a22edcd)

- **Generated At:** 2026-12-28T17:41:23.747643Z
- **Severity:** HIGH | **Outcome:** incident | **Failure Class:** `sql_transformation`
- **Execution Status:** `NOT_EXECUTED` (Read-only advisor — no changes applied)
- **Approval Status:** `PENDING`

## 1. Incident Summary & Root Cause Diagnosis
**Summary:** The last completed refresh was 42 minutes ago. The target is 15 minutes. (component: dispatch-board, outcome: incident)

**Root Cause:** SQL or transformation error on lane-rollup. SQL compilation error. Column s.hub_id is neither grouped nor aggregated in the SELECT list. [ev-8e48860c72] Related snapshot: Revision 8fad21 selects hub_id but retains GROUP BY lane_id. [ev-bd1155aff0]
**Confidence:** 70/100 (medium)

### Supporting evidence
ev-8e48860c72, ev-0a0ebc6abd, ev-306af06699, ev-519c38640b, ev-72fe240ab5, ev-bd1155aff0
### Contradictory evidence
None recorded
### Causal chain
- Signal at dispatch-board: The last completed refresh was 42 minutes ago. The target is 15 minutes.
- [ev-bd1155aff0] 2026-12-27T07:56:00Z · lane-rollup · Revision 8fad21 selects hub_id but retains GROUP BY lane_id.
- [ev-8e48860c72] 2026-12-27T08:01:00Z · lane-rollup · SQL compilation error. Column s.hub_id is neither grouped nor aggregated in the SELECT list.
- [ev-72fe240ab5] 2026-12-27T08:02:00Z · lane-rollup · Completed partitions fell to 0.
- [ev-0a0ebc6abd] 2026-12-27T08:04:00Z · dispatch-mart · Partition publish stopped while waiting for lane-rollup.
- [ev-306af06699] 2026-12-27T08:29:00Z · dispatch-board · Refresh failed. No new partition in dispatch-mart.
- [ev-519c38640b] 2026-12-27T08:29:30Z · dispatch-board · Refresh age 42 min exceeds the 15 min freshness SLA.
- [ev-1d9c48f134] lane-rollup → dispatch-mart (materializes lane totals, also abnormal).
- [ev-09cb985dd9] dispatch-mart → dispatch-board (publishes the latest successful partition, also abnormal).
- [ev-ecde3c4d9a] dispatch-mart → capacity-report (feeds hourly report, exposure only).
### Evidence register
- ev-88651f074d · parcel-events · dependency · undated · {'summary': 'parcel-events -> lane-rollup (supplies scans)', 'source': 'parcel-events', 'target': 'lane-rollup', 'relationship': 'supplies scans'}
- ev-1d9c48f134 · lane-rollup · dependency · undated · {'summary': 'lane-rollup -> dispatch-mart (materializes lane totals)', 'source': 'lane-rollup', 'target': 'dispatch-mart', 'relationship': 'materializes lane totals'}
- ev-09cb985dd9 · dispatch-mart · dependency · undated · {'summary': 'dispatch-mart -> dispatch-board (publishes the latest successful partition)', 'source': 'dispatch-mart', 'target': 'dispatch-board', 'relationship': 'publishes the latest successful partition'}
- ev-ecde3c4d9a · dispatch-mart · dependency · undated · {'summary': 'dispatch-mart -> capacity-report (feeds hourly report)', 'source': 'dispatch-mart', 'target': 'capacity-report', 'relationship': 'feeds hourly report'}
- ev-8e48860c72 · lane-rollup · warehouse · 2026-12-27T08:01:00Z · SQL compilation error. Column s.hub_id is neither grouped nor aggregated in the SELECT list.
- ev-0a0ebc6abd · dispatch-mart · scheduler · 2026-12-27T08:04:00Z · Partition publish stopped while waiting for lane-rollup.
- ev-306af06699 · dispatch-board · dashboard · 2026-12-27T08:29:00Z · Refresh failed. No new partition in dispatch-mart.
- ev-519c38640b · dispatch-board · metrics · 2026-12-27T08:29:30Z · {'summary': 'Refresh age 42 min exceeds the 15 min freshness SLA.', 'name': 'freshness_minutes', 'value': 42, 'baseline': 10, 'unit': None}
- ev-72fe240ab5 · lane-rollup · metrics · 2026-12-27T08:02:00Z · {'summary': 'Completed partitions fell to 0.', 'name': 'published_partitions', 'value': 0, 'baseline': 1, 'unit': None}
- ev-bd1155aff0 · lane-rollup · repository_artifact · 2026-12-27T07:56:00Z · {'summary': 'Revision 8fad21 selects hub_id but retains GROUP BY lane_id.', 'path': 'warehouse/marts/lanes.sql', 'artifact_type': 'sql_artifact', 'current_snippet': 'SELECT s.lane_id, s.hub_id, COUNT(*) AS parcels FROM scans s GROUP BY s.lane_id;', 'previous_snippet': 'SELECT s.lane_id, COUNT(*) AS parcels FROM scans s GROUP BY s.lane_id;', 'commit_sha': '8fad21'}
- ev-28d552aa0b · lane-rollup · deployments · 2026-12-27T07:56:00Z · Revision 8fad21 introduced hub_id to the lane projection.
- ev-545f4458cf · lane-rollup · scheduler · 2026-12-27T07:48:00Z · Previous refresh completed in 84s.
### Confidence Justification
- 6 supporting record(s); mean evidence-strength rating 0.77.
- 1 independent source cluster(s) corroborate the claim.
- Evidence consistency is 100%; 0 contradictory record(s).
- Synthetic bundle evidence caps confidence at 70; live telemetry corroboration is absent.

### Affected Components
- `dispatch-board`
- `lane-rollup`
- `dispatch-mart`

### Hypotheses Evaluated
- **[REJECTED]** Infrastructure or runtime configuration change affecting dispatch-board — Rejected: retrieved logs, metrics, and change artifacts do not implicate this failure domain.
- **[REJECTED]** Application-code defect affecting dispatch-board — Rejected: retrieved logs, metrics, and change artifacts do not implicate this failure domain.
- **[REJECTED]** Transient telemetry spike or false alarm without sustained service degradation — Rejected: 5 corroborated error/anomaly record(s) contradict a transient false alarm.
- **[SUPPORTED]** SQL or transformation error affecting dispatch-board — Supported by 2 domain-aligned record(s) (domain score 18.0).

### Missing Evidence & Limitations
- Live telemetry (website URL probe or live service logs) was not supplied; only synthetic bundle records were used.
- Confirm the intended aggregation grain and expected control totals with the report owner.

## 2. Recommended Remediation (UNEXECUTED)
**Action:** Fix SQL GROUP BY / compilation error in warehouse/marts/lanes.sql (or revert commit 8fad21).
**Affected Files / Services:** lane-rollup, warehouse/marts/lanes.sql
**Current Observed State:**
```
SELECT s.lane_id, s.hub_id, COUNT(*) AS parcels FROM scans s GROUP BY s.lane_id;
```
**Proposed State:**
```
SELECT s.lane_id, s.hub_id, COUNT(*) AS parcels FROM scans s GROUP BY s.lane_id, s.hub_id;
```
**Proposed Patch (NOT APPLIED):**
```diff
--- a/warehouse/marts/lanes.sql
+++ b/warehouse/marts/lanes.sql
@@ -1 +1 @@
-SELECT s.lane_id, s.hub_id, COUNT(*) AS parcels FROM scans s GROUP BY s.lane_id;
+SELECT s.lane_id, s.hub_id, COUNT(*) AS parcels FROM scans s GROUP BY s.lane_id, s.hub_id;
```
**Technical Justification:** Query log recorded a SQL compilation/grouping error.
**Why Minimal:** Minimal SQL grouping correction preserves intended columns without altering table schemas.
**Alternative Options:**
- Revert commit 8fad21 to restore prior materialization.
- Use an explicit aggregation function if column-level grouping is unintended.

## 3. Risk & Impact Assessment
- **Risk Level:** High
- **Failure Probability:** Low to medium (qualitative estimate)
- **Possible Downtime:** Minimal to none for pipeline/SQL/IAM update; exact impact depends on execution schedule.
- **Data Loss / Integrity Risks:** A new grouping column can split existing rows. Verify duplicate keys and control totals before publication.
- **Security Implications:** No credential elevation proposed; maintain existing secret redaction and least-privilege access.
**Operational Impact:**
- Primary affected service: dispatch-board.
- Blast radius scope: 3 upstream of dispatch-board, 3 downstream of lane-rollup. 3 show abnormal evidence. 1 potentially affected..
- Recommended change target(s): lane-rollup, warehouse/marts/lanes.sql.
**Business Impact:**
- Unavailable from technical telemetry — confirm business criticality, SLA penalty, and user exposure with service owner.
**Preconditions & Assumptions:**
- Remediation will be reviewed and manually executed by an authorized engineer outside TraceRoot AI.
- Staging/canary verification will precede production rollout where applicable.
- Verify the simulated findings with production telemetry before planning a change.

## 4. Validation Plan (Proposed — Read-Only)
**Expected Result:** dispatch-board error rate returns to baseline and normal processing resumes without regressions.
**Pre-Remediation Checks:**
- Capture read-only snapshot of current configuration/version for lane-rollup, warehouse/marts/lanes.sql.
- Verify read-only baseline metrics and error logs for dispatch-board immediately prior to change.
**Health Checks & Metrics to Monitor:**
- Check the scheduler run and publication of a fresh partition.
- Error rate (HTTP 4xx/5xx or failed job count)
- Throughput / successful records per minute
- p95 latency and resource utilization (memory/connections)
**Acceptance Criteria:**
- Query compiles and row counts match the agreed grain.
- Control totals match the source and the next refresh meets the SLA.

## 5. Rollback Plan (Proposed)
**Previous Version / Config:** SELECT s.lane_id, COUNT(*) AS parcels FROM scans s GROUP BY s.lane_id;
**Trigger Conditions:**
- Duplicate groups, changed totals or a failed dry run.
- Error rate on dispatch-board increases or fails to recover within 10 minutes of change.
- New regressions appear in downstream consumers or resource exhaustion recurs.
**Rollback Steps:**
1. Restore previous configuration or code revision for lane-rollup, warehouse/marts/lanes.sql.
1. Perform controlled reload/rollout if required by deployment target.
1. Pause replay/backfill tasks until baseline stability is confirmed.
**Rollback Risks:**
- Reverting may re-expose the original failure mode until an alternate fix is prepared.
- Partial batches processed during the change window may require idempotency checks.

---
_Generated by TraceRoot AI Level 2. Remediation execution is strictly disabled at code, tool, and API boundaries._
