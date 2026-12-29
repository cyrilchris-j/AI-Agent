from contextlib import asynccontextmanager
import html
import json
import os
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from .db import (
    get_all,
    get_audit_logs,
    get_one,
    get_usage_summary,
    init_db,
    log_audit_event,
    record_approval_decision,
    save_result,
)
from .models import ApprovalActionRequest, ReinvestigateRequest, RunRequest
from .providers import configured_ai_providers_status, get_provider, provider_mode
from .safety import assert_no_execution_allowed, authorize_approval_action, validate_approval_package_schema
from .scenarios import list_scenarios
from .workflow import run_investigation


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


app = FastAPI(
    title='TraceRoot AI',
    version='2.1.1',
    description='Level 2 Read-only Incident Intelligence, Safe Remediation Recommendation, Risk Assessment, and Human Approval Gate Platform. Execution is permanently disabled.',
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip().rstrip('/') for o in os.getenv('CORS_ORIGINS', 'http://localhost:5173').split(',') if o.strip()],
    allow_methods=['GET', 'POST', 'OPTIONS'],
    allow_headers=['*'],
)

STATIC = Path(__file__).resolve().parent.parent / 'static'
if not STATIC.is_dir():
    STATIC = Path(__file__).resolve().parents[2] / 'dist'


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    fields = ['.'.join(map(str, e['loc'])) for e in exc.errors()[:4]]
    return JSONResponse(status_code=422, content={'detail': 'Invalid request fields: ' + ', '.join(fields)})


@app.get('/', include_in_schema=False)
def dashboard():
    if STATIC.joinpath('index.html').exists():
        return FileResponse(STATIC / 'index.html')
    return {'message': 'TraceRoot API v2 is running. Use the Vite development frontend at port 5173.'}


@app.get('/assets/{asset_path:path}', include_in_schema=False)
def frontend_asset(asset_path: str):
    target = (STATIC / 'assets' / asset_path).resolve()
    if not target.is_relative_to((STATIC / 'assets').resolve()) or not target.is_file():
        raise HTTPException(404, 'Asset not found')
    return FileResponse(target)


@app.get('/api/health')
def health():
    prov = get_provider()
    return {
        'status': 'ok',
        'version': app.version,
        'read_only': True,
        'execution_enabled': False,
        'provider_mode': provider_mode(),
        'provider': prov.name,
        'model': getattr(prov, 'model_id', 'deterministic-local-v2'),
    }


@app.get('/api/scenarios')
def scenarios():
    return list_scenarios()


@app.get('/api/incidents')
def incidents():
    return get_all()


@app.get('/api/incidents/{incident_id}')
def incident(incident_id: str):
    value = get_one(incident_id)
    if not value:
        raise HTTPException(404, 'Incident not found')
    return value


@app.post('/api/investigations', status_code=201)
def investigate(req: RunRequest):
    if not req.signal and not req.bundle and not req.scenario_id and not req.target_url and not req.raw_logs:
        raise HTTPException(422, 'Provide a target_url, raw_logs, signal, bundle, or scenario_id')
    try:
        signal = req.signal or {'title': '', 'component': '', 'description': ''}
        result = run_investigation(
            signal=signal,
            scenario_id=req.scenario_id,
            platform=req.platform,
            bundle=req.bundle,
            target_url=req.target_url,
            raw_logs=req.raw_logs,
            investigation_notes=req.investigation_notes,
        )
        save_result(result)
        return result
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(422, 'Invalid signal, scenario, URL or evidence. Check the input schema.')
    except Exception as e:
        raise HTTPException(500, 'Investigation failed. Verify input against the documented schema.')


def _render_markdown_approval(result: dict) -> str:
    pkg = result.get('approval_package') or {}
    rem = pkg.get('recommended_remediation', {})
    risk = pkg.get('risk_assessment', {})
    val = pkg.get('validation_details', {})
    rb = pkg.get('rollback_details', {})
    app_rec = pkg.get('approval', {})

    lines = [
        f"# TraceRoot AI — Approval Package ({pkg.get('incident_id', result['incident_id'])})",
        '',
        f"- **Generated At:** {pkg.get('generated_at', result.get('generated_at'))}",
        f"- **Severity:** {pkg.get('severity', 'unknown').upper()} | **Outcome:** {pkg.get('outcome', 'unknown')} | **Failure Class:** `{pkg.get('failure_class', 'unknown')}`",
        f"- **Execution Status:** `{pkg.get('execution_status', 'NOT_EXECUTED')}` (Read-only advisor — no changes applied)",
        f"- **Approval Status:** `{app_rec.get('status', 'PENDING')}`",
    ]
    if app_rec.get('reviewer'):
        lines.append(
            f"- **Reviewer:** {app_rec.get('reviewer')} ({app_rec.get('reviewer_role')}) at {app_rec.get('timestamp')} — {app_rec.get('comments') or 'No comments'}"
        )
    lines.extend([
        '',
        '## 1. Incident Summary & Root Cause Diagnosis',
        f"**Summary:** {pkg.get('incident_summary', '')}",
        '',
        f"**Root Cause:** {pkg.get('root_cause', '')}",
        f"**Confidence:** {pkg.get('confidence', 0)}/100 ({pkg.get('confidence_band', 'low')})",
        '',
        '### Supporting evidence',
        ', '.join(pkg.get('supporting_evidence_ids', [])) or 'Insufficient evidence',
        '### Contradictory evidence',
        ', '.join(pkg.get('contradicting_evidence_ids', [])) or 'None recorded',
        '### Causal chain',
        *[f'- {x}' for x in pkg.get('causal_chain', [])],
        '### Evidence register',
        *[f"- {ev['evidence_id']} · {ev['resource_ref']} · {ev['source_name']} · {ev['event_timestamp'] or 'undated'} · {ev['excerpt']}" for ev in pkg.get('evidence', [])],
        '### Confidence Justification',
        *[f'- {r}' for r in pkg.get('confidence_justification', [])],
        '',
        '### Affected Components',
        *[f'- `{c}`' for c in pkg.get('affected_components', [])],
        '',
        '### Hypotheses Evaluated',
        *[
            f"- **[{h.get('status', '').upper()}]** {h.get('statement')} — {h.get('rationale')}"
            for h in pkg.get('hypotheses', [])
        ],
        '',
        '### Missing Evidence & Limitations',
        *([f'- {m}' for m in pkg.get('missing_evidence_and_limitations', [])] or ['- None reported']),
        '',
        '## 2. Recommended Remediation (UNEXECUTED)',
        f"**Action:** {rem.get('action', '')}",
        f"**Affected Files / Services:** {', '.join(rem.get('affected_files_or_services', [])) or 'Unspecified'}",
        f"**Current Observed State:**\n```\n{rem.get('current_observed_state', '')}\n```",
        f"**Proposed State:**\n```\n{rem.get('proposed_state', '')}\n```",
    ])
    if rem.get('proposed_patch'):
        lines.extend(['**Proposed Patch (NOT APPLIED):**', f"```diff\n{rem['proposed_patch']}\n```"])
    lines.extend([
        f"**Technical Justification:** {rem.get('justification', '')}",
        f"**Why Minimal:** {rem.get('minimal_remediation_rationale', '')}",
        '**Alternative Options:**',
        *[f'- {opt}' for opt in rem.get('alternative_options', [])],
        '',
        '## 3. Risk & Impact Assessment',
        f"- **Risk Level:** {risk.get('risk_level', 'Medium')}",
        f"- **Failure Probability:** {risk.get('probability', '')}",
        f"- **Possible Downtime:** {risk.get('possible_downtime', '')}",
        f"- **Data Loss / Integrity Risks:** {risk.get('data_loss_or_integrity_risks', '')}",
        f"- **Security Implications:** {risk.get('security_implications', '')}",
        '**Operational Impact:**',
        *[f'- {x}' for x in risk.get('operational_impact', [])],
        '**Business Impact:**',
        *[f'- {x}' for x in risk.get('business_impact', [])],
        '**Preconditions & Assumptions:**',
        *[f'- {x}' for x in risk.get('assumptions', [])],
        '',
        '## 4. Validation Plan (Proposed — Read-Only)',
        f"**Expected Result:** {val.get('expected_result', '')}",
        '**Pre-Remediation Checks:**',
        *[f'- {x}' for x in val.get('pre_remediation_checks', [])],
        '**Health Checks & Metrics to Monitor:**',
        *[f'- {x}' for x in val.get('health_checks', []) + val.get('metrics_to_monitor', [])],
        '**Acceptance Criteria:**',
        *[f'- {x}' for x in val.get('acceptance_criteria', [])],
        '',
        '## 5. Rollback Plan (Proposed)',
        f"**Previous Version / Config:** {rb.get('previous_version_or_config', '')}",
        '**Trigger Conditions:**',
        *[f'- {x}' for x in rb.get('trigger_conditions', [])],
        '**Rollback Steps:**',
        *[f'1. {x}' for x in rb.get('rollback_steps', [])],
        '**Rollback Risks:**',
        *[f'- {x}' for x in rb.get('rollback_risks', [])],
        '',
        '---',
        '_Generated by TraceRoot AI Level 2. Remediation execution is strictly disabled at code, tool, and API boundaries._',
    ])
    # Escape embedded HTML and remote images in untrusted telemetry.
    return '\n'.join(lines).replace('<', '&lt;').replace('![', '!\\[')


@app.get('/api/incidents/{incident_id}/approval-package')
def get_approval_package(incident_id: str, download: Optional[int] = Query(default=0)):
    result = get_one(incident_id)
    if not result:
        raise HTTPException(404, 'Incident not found')
    pkg = result.get('approval_package')
    if not pkg:
        raise HTTPException(404, 'Approval package unavailable for this legacy record')
    validate_approval_package_schema(pkg)
    headers = {}
    if download:
        headers['Content-Disposition'] = f'attachment; filename="{incident_id}-approval-package.json"'
    return JSONResponse(content=pkg, headers=headers)


@app.get('/api/incidents/{incident_id}/approval-package/markdown', response_class=PlainTextResponse)
def get_approval_markdown(incident_id: str, download: Optional[int] = Query(default=0)):
    result = get_one(incident_id)
    if not result:
        raise HTTPException(404, 'Incident not found')
    md = _render_markdown_approval(result)
    headers = {}
    if download:
        headers['Content-Disposition'] = f'attachment; filename="{incident_id}-approval-report.md"'
    return PlainTextResponse(content=md, media_type='text/markdown; charset=utf-8', headers=headers)


@app.get('/api/incidents/{incident_id}/trace')
def get_trace_export(incident_id: str, download: Optional[int] = Query(default=0)):
    result = get_one(incident_id)
    if not result:
        raise HTTPException(404, 'Incident not found')
    payload = {
        'incident_id': incident_id,
        'generated_at': result.get('generated_at'),
        'bundle_checksum': result.get('bundle_checksum'),
        'execution_status': 'NOT_EXECUTED',
        'safety': result.get('safety', {}),
        'usage': result.get('usage', {}),
        'trace': result.get('trace', []),
    }
    headers = {}
    if download:
        headers['Content-Disposition'] = f'attachment; filename="{incident_id}-trace.json"'
    return JSONResponse(content=payload, headers=headers)


@app.post('/api/incidents/{incident_id}/approval')
def submit_approval(
    incident_id: str,
    req: ApprovalActionRequest,
    authorization: Optional[str] = Header(default=None),
    x_reviewer_token: Optional[str] = Header(default=None),
):
    try:
        assert_no_execution_allowed(req.decision.lower(), {'execute': req.execute})
        role = authorize_approval_action(req.reviewer_role, authorization or x_reviewer_token)
    except PermissionError as e:
        log_audit_event(
            event_type='AUTHZ_DENIED',
            actor=req.reviewer,
            actor_role=req.reviewer_role,
            incident_id=incident_id,
            execution_status='BLOCKED',
            summary=str(e),
            details={'decision': req.decision, 'execute': req.execute},
        )
        raise HTTPException(403, str(e))

    try:
        updated = record_approval_decision(incident_id, req.decision, req.reviewer, role, req.comments)
    except ValueError:
        raise HTTPException(409, 'Decision already recorded. Open the latest package.')
    if not updated:
        raise HTTPException(404, 'Incident not found')
    return {
        'incident_id': incident_id,
        'approval': updated['approval'],
        'execution_status': 'NOT_EXECUTED',
        'message': f"Decision '{updated['approval']['status']}' recorded. Remediation remains NOT_EXECUTED.",
        'approval_package': updated.get('approval_package'),
    }


def rebuild_bundle(prev, signal, extra):
    # Preserve typed records, including diff inputs and dependency edges.
    bundle = {**signal, 'observed_at': signal.get('observed_at') or prev['generated_at'],
              'logs': [], 'events': [], 'metrics': [], 'artifacts': [], 'dependencies': []}
    for ev in prev['investigation']['evidence']:
        kind, ex = ev['source_type'], ev['excerpt']
        # ``event_timestamp`` is optional evidence metadata.  Do not emit a
        # JSON null into the documented incident-bundle contract, which
        # represents an absent timestamp by omitting the property.
        base = {'resource': ev['resource_ref']}
        if ev.get('event_timestamp'):
            base['timestamp'] = ev['event_timestamp']
        if isinstance(ex, dict) and kind == 'service_map':
            bundle['dependencies'].append({**base, **ex, 'evidence': ex.get('summary', '')})
        elif isinstance(ex, dict) and ev['source_name'] == 'repository_artifact':
            bundle['artifacts'].append({**base, **{k:v for k,v in ex.items() if v is not None}})
        elif isinstance(ex, dict) and kind == 'metric':
            bundle['metrics'].append({**base, **{k:v for k,v in ex.items() if v is not None}})
        else:
            bundle['events'].append({**base, 'source':ev['source_name'], 'type':kind,
                                     'excerpt':ex, 'ref': ev.get('source_reference')})
    if extra:
        for section in ('alerts','logs','metrics','events','artifacts','dependencies'):
            bundle.setdefault(section, []).extend(getattr(extra, section))
    return bundle


@app.post('/api/incidents/{incident_id}/reinvestigate', status_code=201)
def reinvestigate_incident(
    incident_id: str,
    req: ReinvestigateRequest,
    authorization: Optional[str] = Header(default=None),
    x_reviewer_token: Optional[str] = Header(default=None),
):
    try:
        role = authorize_approval_action(req.reviewer_role, authorization or x_reviewer_token)
    except PermissionError as e:
        raise HTTPException(403, str(e))

    prev = get_one(incident_id)
    if not prev:
        raise HTTPException(404, 'Incident not found')

    if prev.get('approval', {}).get('status') != 'FURTHER_INVESTIGATION_REQUESTED':
        raise HTTPException(409, 'Record a request for further investigation first.')
    original = prev.get('approval_package') or {}
    signal = original.get('initial_signal') or {'title': prev['detection']['symptom'],
                                                'component': prev['detection']['first_affected_component']}
    platform = prev['usage'].get('source_mode') == 'platform' and not req.additional_evidence
    bundle = None if platform else rebuild_bundle(prev, signal, req.additional_evidence)
    try:
        res = run_investigation(signal=signal, bundle=bundle, platform=platform,
                                investigation_notes=req.focus_notes, follow_up_of=incident_id,
                                simulated=prev['data_mode'] == 'demo')
    except ValueError:
        raise HTTPException(422, 'Invalid follow-up evidence')
    save_result(res)
    log_audit_event(
        event_type='REINVESTIGATION_REQUESTED',
        actor=req.reviewer,
        actor_role=role,
        incident_id=res.incident_id,
        execution_status='NOT_EXECUTED',
        summary=f'Triggered read-only follow-up investigation from {incident_id}.',
        details={'parent_incident_id': incident_id, 'focus_notes': req.focus_notes},
    )
    return res


@app.post('/api/incidents/{incident_id}/execute')
def execute_blocked(incident_id: str, request: Request):
    log_audit_event(
        event_type='EXECUTION_BLOCKED',
        actor=request.headers.get('x-reviewer-id', 'unknown'),
        actor_role=request.headers.get('x-reviewer-role', 'unknown'),
        incident_id=incident_id,
        execution_status='BLOCKED',
        summary='Blocked attempt to call remediation execution endpoint.',
    )
    raise HTTPException(
        403,
        'Remediation execution is permanently disabled by TraceRoot read-only safety policy. Human approval records decision only.',
    )


@app.get('/api/incidents/{incident_id}/report', response_class=HTMLResponse)
def report(incident_id: str):
    result = get_one(incident_id)
    if not result:
        raise HTTPException(404, 'Incident not found')
    return render_html(result)


def render_html(result):
    incident_id = result['incident_id']
    d = result['diagnosis']
    det = result['detection']
    pkg = result.get('approval_package') or {}
    rem = pkg.get('recommended_remediation') or result.get('remediation') or {}
    risk = pkg.get('risk_assessment') or result.get('risk_assessment') or {}
    val = pkg.get('validation_details') or result.get('validation_plan') or {}
    rb = pkg.get('rollback_details') or result.get('rollback_plan') or {}
    app_rec = pkg.get('approval') or result.get('approval') or {'status': 'PENDING'}

    safe = lambda x: html.escape(str(x))
    list_html = lambda values: ''.join(f'<li>{safe(x)}</li>' for x in values) or '<li>None recorded</li>'
    ev = ''.join(
        f"<article><b>{safe(x['evidence_id'])}</b> · {safe(x['source_name'])} ({safe(x['source_type'])}) · {safe(x['resource_ref'])}<p>{safe(x['event_timestamp'] or 'event time unavailable')} · retrieved {safe(x['retrieved_at'])} · {safe('DEMO' if x['simulated'] else result['data_mode'].upper())} · {safe(x['redaction_status'])}</p><blockquote>{safe(x['excerpt'])}</blockquote></article>"
        for x in result['investigation']['evidence']
    ) or '<p>No evidence records retrieved.</p>'
    hs = ''.join(
        f"<article><b>{safe(x['statement'])}</b><p>{safe(x['status'])} · {safe(x['rationale'])}</p><p>Supports: {safe(', '.join(x['supporting_evidence_ids']) or 'none')} · Contradicts: {safe(', '.join(x['contradicting_evidence_ids']) or 'none')}</p></article>"
        for x in result['investigation']['hypotheses']
    )
    timeline = ''.join(
        f"<tr><td>{safe(x['timestamp'])}</td><td>{safe(x['step'])}</td><td>{safe(x['event_type'])}</td><td>{safe(x['summary'])}</td><td>{safe(', '.join(x['evidence_ids']))}</td></tr>"
        for x in result['trace']
    )
    deps = result['investigation']['dependency_map']
    patch_html = f"<pre>{safe(rem['proposed_patch'])}</pre>" if rem.get('proposed_patch') else '<p>No code/config diff generated from retrieved evidence.</p>'

    return f"""<!doctype html><html><head><meta charset='utf-8'><title>TraceRoot Level 2 Approval Report {safe(incident_id)}</title><style>body{{font:15px/1.55 system-ui;max-width:1040px;margin:42px auto;padding:0 24px;color:#182433}}header{{border-bottom:1px solid #ddd;padding-bottom:16px}}section{{margin:28px 0}}article{{margin:12px 0;padding:14px;background:#f6f8fb;border-radius:8px}}pre{{background:#0f172a;color:#e2e8f0;padding:12px;border-radius:8px;overflow:auto;font-size:12px}}table{{width:100%;border-collapse:collapse;font-size:12px}}td,th{{text-align:left;padding:8px;border-bottom:1px solid #e6eaf0;vertical-align:top}}footer{{color:#667085;border-top:1px solid #ddd;padding-top:14px}}.pill{{display:inline-block;padding:4px 10px;border-radius:99px;background:#eef4ff;color:#1e5fb5;font-size:12px;font-weight:600}}</style></head><body>
<header><h1>TraceRoot AI · Level 2 Approval Report</h1><p>{safe(incident_id)} · {safe(result['generated_at'])} · {safe(result['data_mode'].upper())} · <span class='pill'>Execution: NOT_EXECUTED</span> · <span class='pill'>Approval: {safe(app_rec.get('status', 'PENDING'))}</span></p></header>
<section><h2>Detection & Summary</h2><p>{safe(det['outcome'])} · {safe(det['severity'])} · {safe(det['classification'])}</p><p><b>First affected:</b> {safe(det['first_affected_component'])}<br><b>Symptom:</b> {safe(det['symptom'])}<br><b>Detection rationale:</b> {safe(det['rationale'])}<br><b>Business impact:</b> {safe(det.get('business_impact') or 'Unavailable')} · <b>SLA impact:</b> {safe(det.get('sla_impact') or 'Unknown')}</p></section>
<section><h2>Root Cause Diagnosis</h2><p><b>{safe(d['root_cause'])}</b></p><p>Confidence: {d['confidence_score']}% ({safe(d['confidence_band'])})</p><h3>Causal chain</h3><ol>{list_html(d['causal_chain'])}</ol><h3>Confidence reasons</h3><ul>{list_html(d['confidence_reasons'])}</ul><p><b>Supporting evidence IDs:</b> {safe(', '.join(d['supporting_evidence_ids']) or 'None')}<br><b>Contradicting evidence IDs:</b> {safe(', '.join(d['contradicting_evidence_ids']) or 'None')}</p><h3>Missing information & limitations</h3><ul>{list_html(d['missing_information'])}</ul></section>
<section><h2>Hypotheses</h2>{hs or '<p>No hypotheses recorded.</p>'}</section>
<section><h2>Recommended Remediation (UNEXECUTED)</h2><article><p><b>Recommended action:</b> {safe(rem.get('action', 'None'))}</p><p><b>Affected files / services:</b> {safe(', '.join(rem.get('affected_files_or_services', [])) or 'Unspecified')}</p><p><b>Current observed state:</b></p><pre>{safe(rem.get('current_observed_state', 'Unavailable'))}</pre><p><b>Proposed state:</b></p><pre>{safe(rem.get('proposed_state', 'Unavailable'))}</pre><p><b>Proposed patch (not applied):</b></p>{patch_html}<p><b>Justification:</b> {safe(rem.get('justification', ''))}</p><p><b>Minimal change rationale:</b> {safe(rem.get('minimal_remediation_rationale', ''))}</p><h4>Alternatives</h4><ul>{list_html(rem.get('alternative_options', []))}</ul></article></section>
<section><h2>Risk & Impact Assessment</h2><article><p><b>Risk level:</b> {safe(risk.get('risk_level', 'Medium'))} · <b>Failure probability:</b> {safe(risk.get('probability', 'Unavailable'))}</p><p><b>Probability rationale:</b> {safe(risk.get('probability_rationale', ''))}</p><p><b>Possible downtime:</b> {safe(risk.get('possible_downtime', 'Unavailable'))}</p><p><b>Data integrity risks:</b> {safe(risk.get('data_loss_or_integrity_risks', 'Unavailable'))}</p><p><b>Security implications:</b> {safe(risk.get('security_implications', 'Unavailable'))}</p><h4>Operational & business impact</h4><ul>{list_html((risk.get('operational_impact', []) or []) + (risk.get('business_impact', []) or []))}</ul><h4>Preconditions & assumptions</h4><ul>{list_html(risk.get('assumptions', []))}</ul></article></section>
<section><h2>Validation Plan & Rollback Plan (Proposed)</h2><article><h3>Validation Checks</h3><p><b>Expected result:</b> {safe(val.get('expected_result', ''))}</p><ul>{list_html((val.get('pre_remediation_checks', []) or []) + (val.get('health_checks', []) or []) + (val.get('acceptance_criteria', []) or []))}</ul><h3>Rollback Plan</h3><p><b>Previous config/version:</b> {safe(rb.get('previous_version_or_config', 'Unavailable'))}</p><ul>{list_html((rb.get('trigger_conditions', []) or []) + (rb.get('rollback_steps', []) or []))}</ul></article></section>
<section><h2>Human Approval Gate</h2><article><p><b>Status:</b> {safe(app_rec.get('status', 'PENDING'))} · <b>Execution Status:</b> NOT_EXECUTED</p><p><b>Reviewer:</b> {safe(app_rec.get('reviewer') or 'Pending')} · <b>Timestamp:</b> {safe(app_rec.get('timestamp') or 'Pending')}</p><p><b>Comments:</b> {safe(app_rec.get('comments') or 'None')}</p></article></section>
<section><h2>Evidence</h2>{ev}</section>
<section><h2>Dependency & Blast Radius</h2><p>Blast radius: {safe(deps['blast_radius'])}; upstream: {safe(', '.join(deps['upstream']) or 'none')}; downstream: {safe(', '.join(deps['downstream']) or 'none')}</p></section>
<section><h2>Investigation Timeline & Audit Trace</h2><table><thead><tr><th>Timestamp</th><th>Step</th><th>Type</th><th>Summary</th><th>Evidence IDs</th></tr></thead><tbody>{timeline}</tbody></table></section>
<section><h2>Safety & Usage</h2><p>{safe(json.dumps(result['safety'], sort_keys=True))}</p><p>{safe(json.dumps(result['usage'], sort_keys=True))}</p></section>
<footer>Advisor only. Execution permanently disabled. HTML reflects the stored validated JSON approval package.</footer></body></html>"""


@app.get('/api/integrations')
def integrations():
    from .workflow import MAX_INVESTIGATION_LOOPS, MAX_INVESTIGATION_SECONDS, MAX_TOOL_CALLS

    prov = get_provider()
    return {
        'provider_mode': provider_mode(),
        'provider': prov.name,
        'model': getattr(prov, 'model_id', 'deterministic-local-v2'),
        'ai_providers': configured_ai_providers_status(),
        'approval_token_required': bool(os.getenv('APPROVAL_API_TOKEN', '').strip()),
        'sources': [
            {'name': 'Platform snapshots', 'configured': True, 'mode': 'read-only, one-hour window'},
            {'name': 'Local incident bundle', 'configured': True, 'mode': 'read-only'},
            {'name': 'Live Website Probe', 'configured': True, 'mode': 'read-only (SSRF-guarded GET)'},
        ],
        'limits': {
            'tool_calls': MAX_TOOL_CALLS,
            'loops': MAX_INVESTIGATION_LOOPS,
            'seconds': MAX_INVESTIGATION_SECONDS,
        },
        'execution_enabled': False,
        'secrets_exposed': False,
    }


@app.get('/api/audit-logs')
def audit_logs(limit: int = Query(default=100, ge=1, le=500)):
    return get_audit_logs(limit=limit)


@app.get('/api/usage')
def usage():
    return get_usage_summary()


@app.get('/{frontend_path:path}', include_in_schema=False)
def frontend_route(frontend_path: str):
    if frontend_path.startswith('api/'):
        raise HTTPException(404, 'API route not found')
    if STATIC.joinpath('index.html').exists():
        return FileResponse(STATIC / 'index.html')
    raise HTTPException(404, 'Dashboard assets are unavailable; run the Vite frontend in development mode.')
