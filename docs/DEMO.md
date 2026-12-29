# TraceRoot AI Level 2 — Live Demo Instructions & Judge Walkthrough

This guide provides an exact end-to-end demonstration flow showing autonomous root-cause diagnosis, safe remediation recommendations, risk/validation/rollback planning, unseen-bundle generalization, and strict Human Approval Gate non-execution.

## 1. Start the Application

**Option A — One-command Docker Compose:**
```bash
cp .env.example .env
docker compose up --build
```
Open `http://localhost:8000`.

**Option B — Local Development Mode:**
```bash
# Terminal 1 (Backend)
PYTHONPATH=backend uvicorn app.main:app --reload --port 8000

# Terminal 2 (Frontend)
npm run dev
```
Open `http://localhost:5173`.

---

### Start from a single abnormal signal

On Overview choose **Investigate signal**. The dispatch board alert contains no diagnosis. Open the trace and follow the topology, logs, metrics, SQL snapshot and revision history. Check the grouping error on `lane-rollup`, the blocked mart and the stale dashboard. The capacity report is at risk. Its failure is unconfirmed. Show the proposed SQL diff and explain why the reviewer must verify the intended aggregation grain. Check the model telemetry and export the trace before moving on.

## 2. Complete Judge Walkthrough (8-Step Demo Scenario)

### Step 1: Overview & Level 2 Governance KPIs (`/`)
1. Open the **Overview** page.
2. Highlight the top header indicator (`Read-Only · NOT_EXECUTED`) and the two KPI rows showing:
   - Investigated incidents, Active incidents, False alarms, Average investigation time
   - Root causes identified, Pending approvals, Approved / Rejected counts, and **Remediations not executed (`0 executed`)**.
3. Scroll to **Practice incident bundles** or open **Scenario Lab**.

### Step 2: Autonomous Investigation on `data_pipeline` (`/scenarios` → `/incidents/{id}`)
1. Click **Scenario Lab** in the left navigation.
2. Note the banner explaining that all 12 bundles contain raw telemetry only (`ZERO ANSWER KEYS`).
3. Click **Investigate bundle** on **Orders ingest pipeline stalled at extract stage** (`pipeline-failure.json`).
4. On the resulting **Incident diagnosis & approval summary** page, point out:
   - **Alert deduplication:** `1 duplicate alert(s) suppressed` (two identical alerts `al-pip-101`, `al-pip-102` deduplicated).
   - **Root cause diagnosis:** Extracted directly from `pipeline_run` failure & `15000ms` read timeout logs (`confidence: 70%`).
   - **Hypotheses evaluated:** Primary hypothesis marked `supported`; competing `Transient telemetry spike` marked `rejected` with contradicting evidence IDs!

### Step 3: Multi-Step Timeline, Evidence, Dependency Map & Trace
1. Click **Investigation Timeline** and select the incident: show the first telemetry pass followed by artifact reads and confidence progression `0% → 70%`.
2. Open **Evidence Explorer**: show redacted, SHA-256 hashed evidence records tagged `telemetry` vs `artifacts`.
3. Open **Dependency Map**: run and select the **Warehouse export (`gcp`)** incident to show the multi-hop blast radius (`storage-service (upstream)` → `warehouse-export (affected)` → `bi-sync (downstream)`).
4. Open **Investigation Trace**: show tool names, operations, and click **Export Trace JSON**.

### Step 4: Remediation Recommendation, Risk, Validation & Rollback (`/remediations`)
1. Open **Remediation Recommendations** for the pipeline (or SQL `daily-transform`) incident.
2. Show:
   - **Current observed state vs. Proposed target state**
   - **Proposed unified-diff patch preview** (e.g., increasing `read_timeout_seconds: 15` → `45` and enabling `exponential_jitter`, marked `NOT APPLIED`)
   - **Risk & Impact Assessment** (Risk level, uncalibrated failure probability with explicit assumptions, possible downtime, data integrity, security, and business SLA context)
   - **Proposed Validation Plan & Rollback Plan**.

### Step 5: Human Approval Gate & Non-Execution Proof (`/approvals`)
1. Click **Open Approval Gate** (or **Approval Packages** in sidebar).
2. Inspect the **JSON Package** tab (matches Section 7 schema with `execution_status: "NOT_EXECUTED"`).
3. Test **Role Authorization Enforcement:** Change **Role** to `Observer (Read-Only · Blocked)` and click **Approve recommendation** — verify the backend returns **HTTP 403** blocking the action!
4. Switch **Role** back to `Lead SRE (Authorized)`, enter reviewer comment `"Verified minimal config patch; ready for manual PR"`, and click **Approve recommendation (No execution)**.
5. Confirm:
   - Status transitions to `APPROVED` and records reviewer identity, role, timestamp, and comments.
   - `Execution status` remains **`NOT_EXECUTED`** — zero scripts, patches, or restarts ran!
6. Demonstrate **Reject** (e.g., on `false_alarm`) and **Request Further Investigation** (e.g., on `conflicting`), including the **Run read-only re-investigation** button.
7. Export the **Package JSON**, **Markdown**, and **HTML Report** downloads.

### Step 6: False Alarm, Insufficient Evidence & Conflicting Evidence
1. Run **Transient edge gateway latency threshold alert** (`false_alarm`) → confirms `false_alarm` outcome, `Low` risk, recommends alert hysteresis review rather than code/infra changes.
2. Run **Isolated CPU spike on unknown service** (`uncertain`) → confirms `uncertain` outcome, `25/100` low confidence, recommends read-only log/metric gathering.
3. Run **Checkout worker error spike with conflicting downstream health status** (`conflicting`) → shows 2 contradicting evidence IDs, lowered `37/100` confidence, and explicit reconciliation recommendation.

### Step 7: Unseen / Custom Bundle Generalization (`/scenarios`)
1. On **Scenario Lab**, scroll to **Submit Unseen / Custom Incident Bundle (JSON)**.
2. Click **Investigate custom bundle** (testing `inventory-sync` receiving HTTP 429 from `partner-warehouse-api`) or upload a modified `.json` bundle.
3. Verify the agent classifies `api_dependency`, deduplicates its alerts, builds the dependency map, and produces a complete Approval Package without any hardcoded scenario ID!

### Step 8: Security Audit Log & Execution Endpoint Block (`/settings`)
1. Open **Integrations & Settings** to inspect live usage totals (`Remediations executed: 0`) and the **Security & governance audit log**.
2. Optionally run in terminal to prove backend execution blocking:
   ```bash
   curl -i -X POST http://127.0.0.1:8000/api/incidents/inc-99f5d079/execute
   ```
   Observe HTTP `403 Forbidden` and the new `EXECUTION_BLOCKED` entry in `/api/audit-logs`.
