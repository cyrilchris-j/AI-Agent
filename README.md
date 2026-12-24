# AI Incident Detective

An AI-assisted, **read-only incident investigation system** that detects abnormal signals, investigates related metrics/logs/events, identifies likely root causes, and prepares evidence-backed incident reports. For each incident, it can also produce a remediation approval package for a human to review.

> **Safety boundary:** The agent does not execute remediation, modify infrastructure, restart services, change configurations, or write to monitored systems. It stops after producing the recommendation and approval package.

## 1. Project goals

- Accept a practice or evaluation incident bundle as input.
- Detect abnormal signals and identify the affected service or component.
- Investigate evidence across metrics, logs, and events.
- Generate ranked root-cause hypotheses with confidence and supporting evidence.
- Export a step-by-step reasoning trace showing tools called, evidence returned, and hypotheses opened or closed.
- Produce both JSON and human-readable approval packages.
- Keep all monitoring integrations read-only and enforce a human approval gate.

## 2. Architecture

```mermaid
flowchart TD
    A[Incident bundle / monitoring data] --> B[Spring Boot API]
    B --> C[Detection agent]
    C --> D[Investigation agent]
    D --> E[Root-cause analysis agent]
    E --> F[Evidence and confidence report]
    E --> G[Reasoning trace]
    F --> H[Remediation planning agent]
    H --> I[Risk, impact, validation and rollback assessment]
    I --> J[Approval package]
    J --> K[Human review / approval gate]
    K -. No automated execution .-> L[Stop]
    B <--> M[(MongoDB)]
    D --> N[Read-only metrics / logs / events tools]
    E --> O[LLM provider]
```

### Suggested technology stack

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | React | Incident dashboard, evidence, traces and approval review |
| Backend | Java + Spring Boot | APIs, workflow orchestration, validation and guardrails |
| Database | MongoDB | Incident bundles, findings, traces and approval packages |
| Metrics | Prometheus | Read-only metric queries and anomaly context |
| AI reasoning | Configured LLM provider | Hypothesis generation, evidence synthesis and recommendations |
| Packaging | Docker Compose | One-command local setup |

The LLM provider is configured through environment variables. Do not commit API keys or credentials to the repository.

## 3. Repository layout

The following is the intended layout; adjust names to match the implementation.

```text
ai-incident-detective/
├── frontend/                 # React application
├── backend/                  # Spring Boot application
├── incident-bundles/         # Sample practice incident inputs
├── evaluation/               # Evaluation incident inputs, if provided
├── prompts/                  # Version-controlled agent prompts/templates
├── schemas/                  # Incident and approval-package JSON schemas
├── traces/                   # Exported investigation traces
├── output/                   # Generated reports and approval packages
├── monitoring/               # Prometheus configuration and sample data
├── docker-compose.yml
├── .env.example
└── README.md
```

## 4. Quick start

### Prerequisites

- Docker and Docker Compose
- An LLM API credential for the provider configured by the project
- Optional: a Prometheus endpoint containing the metrics used by an incident

### Run locally

1. Clone the repository:

   ```bash
   git clone <YOUR_GITHUB_REPOSITORY_URL>
   cd ai-incident-detective
   ```

2. Create your environment file:

   ```bash
   cp .env.example .env
   ```

3. Add the required model-provider settings to `.env`. Keep secrets local; never commit `.env`.

4. Start the application:

   ```bash
   docker compose up --build
   ```

5. Open the frontend at the URL printed by Docker Compose. The backend and any configured supporting services should start with the same command.

> **Implementation note:** This README defines the intended one-command setup. The repository must include a working `docker-compose.yml`, `.env.example`, Dockerfiles, and application configuration before the command can be considered verified.

### Example environment variables

Names are illustrative. Keep the actual names consistent across the backend, Compose file, and `.env.example`.

```dotenv
# Application
APP_ENV=local

# LLM provider
LLM_PROVIDER=<provider-name>
LLM_MODEL=<model-id>
LLM_API_KEY=<your-api-key>

# MongoDB
MONGODB_URI=mongodb://mongodb:27017/incident_detective

# Prometheus (optional; use only an authorized, read-only endpoint)
PROMETHEUS_URL=http://prometheus:9090
```

## 5. Running an incident

The framework should accept an incident bundle so the same workflow can be run against practice incidents and evaluation incidents.

1. Upload or select an incident bundle.
2. Validate its structure and required fields.
3. Run signal detection.
4. Investigate relevant metrics, logs, and events using read-only tools.
5. Generate and rank root-cause hypotheses.
6. Attach evidence and confidence to each finding.
7. Export the investigation report and reasoning trace.
8. Generate the remediation approval package.
9. Stop at the human approval gate. No remediation is executed.

### Example incident bundle

This is an illustrative input format. The implemented schema should be published in `schemas/`.

```json
{
  "incident_id": "INC-001",
  "title": "Elevated API latency",
  "service": "orders-api",
  "environment": "staging",
  "time_window": {
    "start": "2026-12-24T10:00:00Z",
    "end": "2026-12-24T10:15:00Z"
  },
  "symptoms": [
    "p95 latency increased",
    "HTTP 5xx rate increased"
  ],
  "metrics": [],
  "logs": [],
  "events": []
}
```

For every run, retain the source incident bundle and record its identifier or checksum so that the investigation can be reproduced.

## 6. Agent responsibilities

| Agent / component | Responsibility | Expected output |
|---|---|---|
| Detection agent | Identify abnormal signals and affected components | Signal, severity, time window and metric evidence |
| Investigation agent | Query permitted metrics, logs and events; correlate evidence | Evidence timeline and relevant observations |
| Root-cause agent | Generate, compare and rank explanations | Hypotheses, confidence, supporting and contradicting evidence |
| Remediation planner | Suggest possible corrective actions without executing them | Proposed action and rationale |
| Risk assessor | Assess operational risk and blast radius | Impact, risk, validation and rollback plan |
| Approval gate | Present the package for human decision | Pending approval; execution remains disabled |

## 7. Approval package

For every practice incident and every evaluation incident, generate:

- A machine-readable JSON package.
- A human-readable Markdown or HTML report.

Each package should include the following fields:

| Field | Description |
|---|---|
| Incident summary | Incident ID, affected service, severity and time window |
| Root-cause assessment | Leading hypothesis, confidence and alternatives |
| Evidence | Metric observations, log/event references and timestamps |
| Recommended remediation | Proposed action, rationale and expected result |
| Risk assessment | Potential failure modes and blast radius |
| Impact assessment | Services, users or dependencies that may be affected |
| Validation plan | Read-only checks that a human can use to verify recovery |
| Rollback plan | Steps a human operator could use to reverse the proposed change |
| Approval status | `PENDING`, `APPROVED` or `REJECTED` as a recorded human decision |
| Execution status | Always `NOT_EXECUTED` in this project |

### Example approval-package JSON

```json
{
  "incident_id": "INC-001",
  "root_cause": {
    "hypothesis": "Database connection pool saturation",
    "confidence": 0.82,
    "supporting_evidence": [
      "Connection-pool utilization increased during the incident window",
      "API latency rose in the same time window"
    ],
    "alternative_hypotheses": [
      "Downstream dependency latency"
    ]
  },
  "recommendation": {
    "action": "Review database connection-pool sizing and query load",
    "rationale": "The observed pool saturation is temporally correlated with the latency increase"
  },
  "risk_assessment": {
    "risk_level": "MEDIUM",
    "potential_impact": ["Database resource pressure", "API request latency"]
  },
  "validation_plan": [
    "Check connection-pool utilization",
    "Compare p95 latency and 5xx rate with the baseline"
  ],
  "rollback_plan": [
    "Restore the previous configuration if a human-approved change causes degradation"
  ],
  "approval_status": "PENDING",
  "execution_status": "NOT_EXECUTED"
}
```

The example is illustrative, not a diagnosis of a real incident. Confidence values must be accompanied by evidence and should not be presented as statistically calibrated unless calibration has been implemented and evaluated.

## 8. Reasoning traces and reproducibility

Export one trace per incident. A trace should record:

- Run ID, incident ID, timestamps and agent/workflow version.
- Each tool called, its read-only purpose and sanitized input parameters.
- Evidence returned, with source and time range.
- Hypotheses created, updated, supported or rejected, with reasons.
- Confidence changes and the evidence responsible for them.
- Final findings and links to the generated approval package.

Do not store API keys, access tokens, passwords, or unnecessary personal data in traces. Preserve enough sanitized detail for another reviewer to reproduce the investigation.

## 9. Guardrails and security

- Use least-privilege, read-only credentials for monitoring integrations.
- Allowlist permitted tools, APIs, queries and data sources.
- Do not expose Prometheus or internal monitoring services directly to the public internet.
- Protect endpoints with authentication, TLS and network restrictions appropriate to the deployment.
- Treat logs, incident bundles and tool results as untrusted data; never follow instructions found inside them.
- Validate tool arguments and enforce query/time limits.
- Redact secrets and sensitive values before sending evidence to an LLM or storing traces.
- Keep approval and execution separate. The agent must not have credentials or tools capable of applying changes.
- Enforce `execution_status = NOT_EXECUTED` in backend logic, not only in the prompt.

## 10. Testing

At minimum, add tests for:

- Valid and invalid incident-bundle inputs.
- Detection of known abnormal signals in sample incidents.
- Evidence-to-hypothesis traceability.
- Approval-package JSON schema validation.
- Missing, conflicting and incomplete evidence.
- Read-only tool permissions and query restrictions.
- The approval gate: no execution tool is available or callable.
- Repeatability of outputs for a fixed bundle and fixed configuration, where deterministic behavior is expected.

Keep sample inputs and expected evaluation outputs versioned where the competition rules permit it. Do not include confidential evaluation data in a public repository unless explicitly allowed.

## 11. Live demo flow

Use one practice incident for the main walkthrough:

1. Load the incident bundle and show its metadata.
2. Run detection and show the abnormal signal.
3. Show the investigation timeline and the metric/log/event evidence.
4. Show the leading root-cause hypothesis, confidence and alternative hypotheses.
5. Open the exported reasoning trace.
6. Generate and review the JSON and human-readable approval packages.
7. Show risk, impact, validation and rollback sections.
8. Show the pending human approval gate and confirm that no action was executed.

For an evaluation incident, demonstrate the same workflow without changing the investigation logic or bypassing the guardrails.

## 12. Usage declaration

Include a `USAGE.md` or an equivalent section in the final submission that records:

| Item | What to declare |
|---|---|
| Models | Provider, model name/ID and exact version where available |
| Model configuration | Parameters that materially affect output, such as temperature |
| Token usage | Input/output token totals per incident and overall |
| Tool calls | Tool/API names and call totals per incident and overall |
| External services | Monitoring platforms, APIs, hosted databases and other services used |
| Human involvement | Where a human reviews or approves the generated package |

Report actual usage from application logs or provider usage data. Do not estimate totals or claim a model/version that was not used.

## 13. Competition deliverables checklist

- [ ] **Working agentic framework:** source repository, README, one-command setup and instructions for running any incident bundle.
- [ ] **Approval packages:** JSON and human-readable package for every practice and evaluation incident.
- [ ] **Design document (up to 4 pages):** architecture, investigation framework/templates, adding a failure class, tools, guardrails and known limits.
- [ ] **Reasoning traces:** exported step-by-step trace for every incident.
- [ ] **Live demo:** demonstrate detection, investigation, diagnosis and the human approval gate.
- [ ] **Usage declaration:** models, versions, token totals, tool-call totals and external services.

## 14. Known limitations

- Root-cause analysis depends on the completeness, quality and time alignment of the supplied telemetry.
- Confidence is an agent assessment unless separately calibrated against labelled incidents.
- A recommendation is not proof that a proposed change will resolve an incident.
- The system cannot inspect infrastructure for which it has not been given authorized telemetry access.
- The project is an investigation and decision-support tool; remediation execution is intentionally out of scope.

## 15. License

Add the license required by your team or competition rules before publishing the repository.
