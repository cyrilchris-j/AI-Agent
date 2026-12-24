from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse
from .models import RunRequest, Signal
from .workflow import run_investigation
from .scenarios import list_scenarios
from .db import init_db, save_result, get_all, get_one
from .adapters import GitHubAdapter, GoogleCloudAdapter, InstanaAdapter
import html, json, os
from pathlib import Path

@asynccontextmanager
async def lifespan(app):
    init_db(); yield
app=FastAPI(title='TraceRoot AI',version='1.0.0',description='Read-only incident intelligence and diagnosis. No remediation operations are available.',lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=os.getenv('CORS_ORIGINS','http://localhost:5173').split(','),allow_methods=['GET','POST'],allow_headers=['*'])
STATIC=Path(__file__).resolve().parent.parent/'static'
@app.get('/',include_in_schema=False)
def dashboard():
    if STATIC.joinpath('index.html').exists(): return FileResponse(STATIC/'index.html')
    return {'message':'TraceRoot API is running. Use the Vite development frontend at port 5173.'}
@app.get('/assets/{asset_path:path}',include_in_schema=False)
def frontend_asset(asset_path: str):
    target=(STATIC/'assets'/asset_path).resolve()
    if not target.is_relative_to((STATIC/'assets').resolve()) or not target.is_file(): raise HTTPException(404,'Asset not found')
    return FileResponse(target)

@app.get('/api/health')
def health(): return {'status':'ok','read_only':True,'provider':os.getenv('LLM_PROVIDER','mock')}
@app.get('/api/scenarios')
def scenarios(): return list_scenarios()
@app.get('/api/incidents')
def incidents(): return get_all()
@app.get('/api/incidents/{incident_id}')
def incident(incident_id: str):
    value=get_one(incident_id)
    if not value: raise HTTPException(404,'Incident not found')
    return value
@app.post('/api/investigations',status_code=201)
def investigate(req: RunRequest):
    if not req.signal and not req.scenario_id: raise HTTPException(422,'Provide a signal or scenario_id')
    try:
        signal=req.signal or {'title':'Practice incident','component':'','description':''}
        result=run_investigation(signal,req.scenario_id); save_result(result); return result
    except ValueError as e: raise HTTPException(422,str(e))
    except Exception as e: raise HTTPException(500,f'Investigation failed safely: {e}')
@app.get('/api/incidents/{incident_id}/report',response_class=HTMLResponse)
def report(incident_id: str):
    result=get_one(incident_id)
    if not result: raise HTTPException(404,'Incident not found')
    d=result['diagnosis']; det=result['detection'];
    safe=lambda x: html.escape(str(x))
    list_html=lambda values: ''.join(f'<li>{safe(x)}</li>' for x in values) or '<li>None recorded</li>'
    ev=''.join(f"<article><b>{safe(x['evidence_id'])}</b> · {safe(x['source_name'])} ({safe(x['source_type'])}) · {safe(x['resource_ref'])}<p>{safe(x['event_timestamp'] or 'event time unavailable')} · retrieved {safe(x['retrieved_at'])} · {safe('DEMO' if x['simulated'] else 'LIVE')} · {safe(x['redaction_status'])}</p><blockquote>{safe(x['excerpt'])}</blockquote></article>" for x in result['investigation']['evidence']) or '<p>No evidence records retrieved.</p>'
    hs=''.join(f"<article><b>{safe(x['statement'])}</b><p>{safe(x['status'])} · {safe(x['rationale'])}</p><p>Supports: {safe(', '.join(x['supporting_evidence_ids']) or 'none')} · Contradicts: {safe(', '.join(x['contradicting_evidence_ids']) or 'none')}</p></article>" for x in result['investigation']['hypotheses'])
    timeline=''.join(f"<tr><td>{safe(x['timestamp'])}</td><td>{safe(x['step'])}</td><td>{safe(x['event_type'])}</td><td>{safe(x['summary'])}</td><td>{safe(', '.join(x['evidence_ids']))}</td></tr>" for x in result['trace'])
    deps=result['investigation']['dependency_map']
    return f"""<!doctype html><html><head><meta charset='utf-8'><title>TraceRoot report {safe(incident_id)}</title><style>body{{font:15px/1.55 system-ui;max-width:1000px;margin:42px auto;padding:0 24px;color:#182433}}header{{border-bottom:1px solid #ddd;padding-bottom:16px}}section{{margin:28px 0}}article{{margin:12px 0;padding:14px;background:#f6f8fb;border-radius:8px}}table{{width:100%;border-collapse:collapse;font-size:12px}}td,th{{text-align:left;padding:8px;border-bottom:1px solid #e6eaf0;vertical-align:top}}footer{{color:#667085;border-top:1px solid #ddd;padding-top:14px}}.badge{{color:#1e5fb5}}</style></head><body><header><h1>TraceRoot AI · Incident report</h1><p>{safe(incident_id)} · {safe(result['generated_at'])} · {safe(result['data_mode'].upper())} · Read-only</p></header><section><h2>Detection</h2><p>{safe(det['outcome'])} · {safe(det['severity'])} · {safe(det['classification'])}</p><p><b>First affected:</b> {safe(det['first_affected_component'])}<br><b>Symptom:</b> {safe(det['symptom'])}<br><b>Detection rationale:</b> {safe(det['rationale'])}<br><b>Business impact:</b> {safe(det.get('business_impact') or 'Unknown')} · <b>SLA impact:</b> {safe(det.get('sla_impact') or 'Unknown')}</p></section><section><h2>Diagnosis</h2><p><b>{safe(d['root_cause'])}</b></p><p>Confidence: {d['confidence_score']}% ({safe(d['confidence_band'])})</p><h3>Causal chain</h3><ol>{list_html(d['causal_chain'])}</ol><h3>Confidence reasons</h3><ul>{list_html(d['confidence_reasons'])}</ul><p><b>Supporting evidence IDs:</b> {safe(', '.join(d['supporting_evidence_ids']) or 'None')}<br><b>Contradicting evidence IDs:</b> {safe(', '.join(d['contradicting_evidence_ids']) or 'None')}</p><h3>Missing information</h3><ul>{list_html(d['missing_information'])}</ul><h3>Unresolved hypotheses</h3><ul>{list_html(d['unresolved_hypotheses'])}</ul></section><section><h2>Hypotheses</h2>{hs or '<p>No hypotheses recorded.</p>'}</section><section><h2>Evidence</h2>{ev}</section><section><h2>Dependency map</h2><p>Blast radius: {safe(deps['blast_radius'])}; upstream: {safe(', '.join(deps['upstream']) or 'unknown')}; downstream: {safe(', '.join(deps['downstream']) or 'unknown')}</p><p>Nodes: {safe(json.dumps(deps['nodes']))}<br>Relationships: {safe(json.dumps(deps['edges']))}</p></section><section><h2>Investigation timeline and audit trace</h2><table><thead><tr><th>Timestamp</th><th>Step</th><th>Type</th><th>Summary</th><th>Evidence IDs</th></tr></thead><tbody>{timeline}</tbody></table></section><section><h2>Safety and usage</h2><p>{safe(json.dumps(result['safety'],sort_keys=True))}</p><p>{safe(json.dumps(result['usage'],sort_keys=True))}</p></section><footer>Advisor only. No changes applied. HTML reflects the stored validated JSON diagnosis package.</footer></body></html>"""
@app.get('/api/integrations')
def integrations():
    from .providers import get_provider
    from .workflow import MAX_TOOL_CALLS, MAX_INVESTIGATION_LOOPS, MAX_INVESTIGATION_SECONDS
    return {'provider':get_provider().name,'sources':[{'name':a.name,'configured':a.available(),'mode':'read-only'} for a in (GitHubAdapter(),GoogleCloudAdapter(),InstanaAdapter())],'limits':{'tool_calls':MAX_TOOL_CALLS,'loops':MAX_INVESTIGATION_LOOPS,'seconds':MAX_INVESTIGATION_SECONDS},'secrets_exposed':False}

@app.get('/{frontend_path:path}',include_in_schema=False)
def frontend_route(frontend_path: str):
    if frontend_path.startswith('api/'): raise HTTPException(404,'API route not found')
    if STATIC.joinpath('index.html').exists(): return FileResponse(STATIC/'index.html')
    raise HTTPException(404,'Dashboard assets are unavailable; run the Vite frontend in development mode.')

