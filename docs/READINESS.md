# TraceRoot AI readiness review

The repository implements the two hackathon workflows. Local verification covers the simulated dispatch platform, all nine listed failure classes, review decisions and incomplete evidence. The [hosted dispatch test](../USAGE.md) used a Groq fallback. Gemini returned errors during that run. A repeatable local integration suite exercises all three reviewer decisions against a temporary FastAPI and SQLite instance.

## Requirements and evidence

| FAQ | Capability | Verification and limits |
|---|---|---|
| Q1–15 | Single signal through diagnosis and recommendation | [Dispatch alert](../platform/signal.json) starts five independent snapshot reads. [Trace](../output/traces/platform-trace.json) shows the path from the dashboard to the SQL job. The platform is a simulation. |
| Q16–24 | Input, triage and correlation | Structured signals, pasted log text, JSON bundles and explicit HTTP checks are available. Tests cover duplicate, related and independent alerts. A description alone can yield an inconclusive result. |
| Q25–30, Q75 | Diversity and unseen cases | [Results](../output/results.md) cover nine domains, a false alarm, sparse data, conflicting signals and the dispatch alert. Tests change the upstream fault and remove evidence. Unknown inputs rely on vocabulary, source types and a generic fallback. Hidden-case accuracy is unmeasured. |
| Q31–40 | Agent behavior and AI | [Graph](../backend/app/workflow.py) selects tools, re-evaluates hypotheses and can collect additional evidence. The local engine determines the diagnosis. Cloud providers propose hypotheses and cited interpretations. Tests mock provider calls, including model discovery, rate limits and outages. |
| Q41–49, Q59 | Grounding, impact and uncertainty | Each exported incident includes severity rationale, dependency relationships, evidence, timeline, hypotheses, causal chain, confidence and missing information. All 13 exports pass schema and evidence-reference checks. A valid reference still needs a human check that its content supports the claim. |
| Q50–58 | Read-only controls | Named readers access the snapshots. The app writes investigation results and review history to its own database. Tests exercise quarantining, masking, reviewer roles, token checks, terminal decisions and the disabled execution endpoint. Masking and injection detection use heuristics. Only use sanitized demo data. |
| Q55, Q60–63 | Approval package | [JSON](../output/approval-packages/platform-approval-package.json) and [readable report](../output/approval-packages/platform-approval-report.md) include proposal, target, risks, impact, validation and rollback. Approve, reject and request further investigation are tested. Follow-up runs receive new IDs. Approved proposals stay `NOT_EXECUTED`. |
| Q64–73 | Deliverables | [Setup](../README.md), [12 bundles](../incident-bundles/), [presentation](../output/TraceRoot.pptx), [four-page design](../output/pdf/TraceRoot-design.pdf), [video](../output/TraceRoot-demo.mp4), [walkthrough](DEMO.md), [reports](../output/approval-packages/) and [traces](../output/traces/) are included. The deck contains 12 slides and the video decodes for 73 seconds. Content quality, team authorship, license compliance and judge access require team review. |
| Q74–85 | Efficiency and transparency | [Usage declaration](../USAGE.md) and [recorded totals](../output/usage.json) document the offline run. Prompt files and per-attempt settings are available. The 54 reads and zero model calls describe the offline run only. |

## Hosted demonstration checks

1. Confirm the new build is running. The updated [health endpoint](https://ai-agent-70yv.onrender.com/api/health) includes `provider_mode`. With auto selection and both keys, expect `provider_mode=auto` and `provider=multi`. The earlier hosted build reported both keys configured and accepted the [Vercel dashboard](https://ai-agentiitm.vercel.app) origin. Configuration alone cannot verify working inference.
2. Before shared review, set a private `APPROVAL_API_TOKEN` on Render. The inspected deployment reported `approval_token_required=false`. Restrict access to incident history separately. The token only protects review and follow-up actions. Confirm history survives redeployments if needed.
3. Use **Investigate signal**. Check individual HTTP attempts, model IDs, token counts and accepted analyses. Record any provider fallback honestly. Export the incident package and trace. Capture live usage separately from the offline totals.
4. Show the panel how the diagnosis changes when an upstream log changes or a source disappears. Demonstrate a separate review decision and verify that execution stays disabled. Keep the local demo ready for network interruptions.

## Repeatable checks

Run `./start.sh` once for local installation. In another terminal at the repository root run the following commands.

```sh
PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests
npm test
npm run build
.venv/bin/python scripts/test_dashboard.py
LLM_PROVIDER=mock PYTHONPATH=backend .venv/bin/python -m app.cli --signal platform/signal.json --out output/cli-eval
```

The local setup was exercised with SQLite. The HTTP checks covered the built dashboard assets and incident, package, Markdown, HTML and trace endpoints. UI tests used jsdom. A full browser session and Docker Compose with PostgreSQL remain unverified.
