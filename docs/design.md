# TraceRoot AI

## Architecture and investigation boundary

A stale dashboard can be several dependencies away from the failing job. TraceRoot accepts one symptom and produces a reviewable diagnosis, an unexecuted proposal and the supporting records.

### Entry points and storage

The React dashboard and the CLI use the same Python investigation graph. FastAPI validates submissions with Pydantic and exposes incident, trace and approval exports. SQLite or PostgreSQL stores TraceRoot's own results and audit events. The CLI writes reports to a directory the evaluator selects. Neither path writes to the monitored platform.

### A reproducible data platform

The dispatch simulation separates the alert in platform/signal.json from five source files. Dependencies connect parcel events to a lane aggregation, a dispatch mart and two consumers. Separate logs, metrics, revision history and SQL snapshots describe what happened. The agent never receives a solution label or an incident-specific query.

Each platform tool reads one named file through a fixed mapping. The agent starts at the alerted component, walks upstream and filters records to the preceding hour. Static topology remains available without event times. An unrelated billing fault and an older authorization failure exercise scope filtering.

### Other input paths

An incident bundle supplies logs, metrics, events, dependencies and artifacts. The adapter indexes types and stages before individual reads. An optional public health check performs a GET only for an explicit request URL. Raw log intake keeps up to 30 lines of 1,000 characters each. A free-text symptom alone may yield insufficient evidence.

### Operational boundary

Use a read-only mount for the snapshot directory in shared environments. Only the review database and report location need write access. The graph exposes no shell, repository writer, deployment client or database mutation tool. Human approval records a decision and ends the workflow.

## How the agent tests a hypothesis

The 13-node LangGraph workflow has a conditional loop between evaluation and collection. It records observable choices, tool outputs and changed hypotheses so a reviewer can reconstruct a run.

### Intake and planning

The agent strips known answer fields, masks sensitive text and records an input checksum. It groups duplicate fingerprints and uses graph connectivity to separate alert groups. Initial hypotheses include a transient alert and a possible runtime change. Groq and Gemini can suggest additional explanations before any retrieved records reach a model.

### Retrieval and revision

In platform mode the first pass reads topology, logs and metrics. The second checks artifacts and revision history if the first pass leaves a failure or an unresolved signal. A code, SQL or schema lead moves the corresponding snapshot earlier in the plan. For submitted bundles, available record types determine which additional readers can contribute.

The agent scores observed source types and domain terms, then recomputes scores after retrieval. A leading class can change between passes. Each evaluation records status and evidence identifiers. Ten tool calls, two passes and a 60-second scheduling budget are the defaults. A missing source or exhausted budget appears in the result.

### Evidence and impact

Every record has a source, resource, retrieval time, optional event time, content hash and evidence ID. Edges point from producer to consumer. A cycle-safe traversal finds upstream candidates, and the strongest domain-aligned failure on that path identifies a suspected origin. Observed errors and downstream exposure remain separate.

### Extension point

To add a failure family, extend FailureDomain and DOMAIN_RULES, then add a test with changed resources and a case with missing evidence. Map a new source type to a named reader. Add a targeted proposal and validation checks only if its evidence supports them. Unrecognized conditions use a generic investigation path.

## Evidence quality and the proposed change

TraceRoot uses a confidence score to describe the strength of a finding. A score of 70 does not mean a 70 percent probability that a repair will work.

### Detection and confidence

Direct failures and corroborating anomalies support incident detection. Evidence of recovery without sustained errors can support a false alarm. Isolated samples and ordinary logs remain uncertain. Severity considers production context, abnormal observations, impact cues and available service objectives.

The base score combines source reliability (35%), evidence coverage (25%), source diversity (25%) and consistency (15%). Probe observations and artifacts can adjust it. Each contradiction costs eight points. Uncertain outcomes cap at 35, unclassified incidents at 44 and purely simulated evidence at 70. The weights are heuristics that require calibration on independent data.

### Dispatch incident on 27 December 2026

At 07:56 UTC revision 8fad21 selected hub_id without grouping it. At 08:01 the warehouse rejected the query. No partition completed, the mart stopped publishing at 08:04 and the dashboard missed its freshness target. A second consumer, the capacity report, shares that mart. Its own failure remains unconfirmed.

The proposed diff adds s.hub_id to GROUP BY. A reviewer must verify that the report should have one row per lane and hub. If it needs one row per lane, removing the added projection may be safer. Compare source totals and duplicate keys on a staged partition before any separate deployment decision.

### Recovery and uncertainty

A failed dry run, duplicate groups or changed totals should stop rollout. The package preserves the earlier query for rollback review. For conflicting or insufficient evidence the agent can request specific observations and withhold a patch. A reviewer may request a linked investigation with extra telemetry.

## Controls, evaluation and limitations

The application keeps cloud model advice separate from the local diagnosis. The approval package records both the evidence and the operational limits of the run.

### Model and data handling

Configured providers receive a bounded, redacted signal and later a selection of evidence. The parser accepts structured suggestions with references present in that model's input. Invalid or missing references discard the response. Valid references establish provenance, not semantic correctness. A reviewer must still compare the interpretation with the record.

The system treats instructions in logs as data. Pattern checks can quarantine records and suppress external synthesis. Redaction is heuristic. Use sanitized fixtures or offline mode for sensitive data. The shared reviewer token is suitable for a controlled demo. Production needs authenticated identity, access controls on reads, egress restrictions and an audit retention policy.

### Approval contract

Draft 2020-12 JSON Schema validates the package. Additional checks resolve citations and enforce execution_allowed=false. A compare-and-set update records one terminal reviewer decision per pending package. A follow-up creates a new pending ID and preserves the original. The execution endpoint returns HTTP 403 even after approval.

### Reproducibility

The offline export includes 12 telemetry bundles and one platform signal. Each package has a human-readable report and a trace with usage measurements. Tests change the upstream failure, remove a source and check concurrent provider accounting. Synthetic examples establish behavior on these fixtures. Hidden-case performance remains unknown.

### Known limits and next steps

Domain matching relies on vocabulary and source labels. Query and configuration diffs cover simple patterns. Static exports can miss changes outside the time window. Future work should add read-only provider connectors, dialect-aware SQL validation and calibration on a separate incident corpus.
