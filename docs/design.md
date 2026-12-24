# TraceRoot AI — Level 1 Design Note

## Product intent

TraceRoot supports an incident responder from signal intake through a reviewable root cause assessment. It is an advisor-only system. A run can conclude that an alert is a likely incident, a likely false alarm, or uncertain. Reports distinguish observed symptoms from proposed explanations, attach retrieved evidence IDs to claims, calculate a conservative confidence band, list gaps, and stop for a human.

## Architecture

```mermaid
flowchart TB
  UI[React + Vite dashboard] --> API[FastAPI request validation]
  API --> GRAPH[LangGraph state graph]
  API --> DB[(PostgreSQL / SQLite report store)]
  GRAPH --> SAFE[Redaction + injection scan + evidence validation]
  GRAPH --> PROVIDER[Mock or configured watsonx SDK hypothesis helper]
  GRAPH --> LOCAL[Local bundle adapter]
  GRAPH --> GH[GitHub commit retrieval]
  GRAPH --> GCP[Cloud Logging retrieval]
  GRAPH --> INST[Instana service retrieval]
  GRAPH --> REPORT[Pydantic JSON package + HTML view]
```

The workflow uses explicit nodes for ingest, anomaly detection, classification, candidate hypotheses, source planning, evidence retrieval, correlation, dependency tracing, hypothesis evaluation, diagnosis, and export. The router allows one bounded retry when a first pass has no evidence; source/tool budgets cap work. All transitions, source calls, unavailable sources, decisions and evidence IDs are stored in the audit trace. Trace summaries are concise rationales, not hidden chain-of-thought.

## Evidence and confidence

Adapters return a common record: unique evidence ID, source/type, resource, event and retrieval timestamps, excerpt, content digest/reference, redaction status and demo/live provenance. The backend assigns the IDs and checks that diagnosis references belong to the current run. Retrieved text is treated as untrusted data. Credentials and common secret patterns are masked before evidence persistence; prompt-injection-like content is flagged and is never interpreted as an instruction.

The deterministic confidence score weights mean evidence strength (35%), evidence coverage up to three supporting records (25%), independent live source corroboration up to three sources (25%), and consistency after contradictory records (15%), then subtracts eight points per contradiction. Source type weights include metrics 0.75, logs 0.72, pipeline runs and schemas 0.82, configuration 0.80, history 0.76, and 0.55 when unknown. Synthetic-only evidence is capped at 70. Uncertain/no-evidence outcomes use conservative fixed scores of 28/15. It deliberately avoids interpreting model confidence and will need calibration against labeled incidents before operational use. Optional watsonx generation adds candidate hypotheses only; the model does not decide whether to call tools or assert evidence-backed causes.

## Safety boundary

The adapters expose GET/list/fetch-style methods only. There is no arbitrary URL, shell, unrestricted SQL, code-edit, permission-change, restart, deploy, commit, or remediation tool. Integration configuration stays in backend environment variables. TraceRoot's own SQLAlchemy database stores reports; it is not an adapter for querying or changing investigated data stores. The assistant ends at diagnosis and human review.

## Scope and limitations

Synthetic local bundles cover nine reusable failure classes, false alarms, and insufficient evidence. They are marked as demo and do not represent live telemetry. Optional GitHub, GCP Logging, and Instana connectors fail independently when configuration or service access is missing. GCP Monitoring/BigQuery metadata and Instana trace/metric collection remain future connector work. The deterministic local engine is the default. watsonx.ai may propose hypotheses when configured, while source decisions and confidence remain deterministic. Live credentials and source account behavior have not been verified in this delivery.
