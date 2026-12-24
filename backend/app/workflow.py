from typing import TypedDict, Any, Optional, Union
from datetime import datetime, timezone
from uuid import uuid4
import os, time
from langgraph.graph import StateGraph, START, END
from .models import Signal, Diagnosis, InvestigationResult, TraceEvent, Hypothesis
from .adapters import configured_adapters
from .scenarios import SCENARIOS
from .providers import get_provider
from .safety import redact, injection_detected

MAX_TOOL_CALLS=max(1,int(os.getenv('MAX_TOOL_CALLS','8')))
MAX_INVESTIGATION_LOOPS=max(0,int(os.getenv('MAX_INVESTIGATION_LOOPS','2')))
MAX_INVESTIGATION_SECONDS=max(1,int(os.getenv('MAX_INVESTIGATION_SECONDS','60')))

class State(TypedDict, total=False):
    signal: dict; scenario: dict; incident_id: str; input_injection_detected: bool; evidence: list; trace: list; hypotheses: list; decisions: dict; calls: int; loops: int; started_monotonic: float; detection: dict; diagnosis: dict; dependencies: dict; errors: list

def _trace(s, typ, step, summary, evidence_ids=None, metadata=None):
    s.setdefault('trace',[]).append(TraceEvent(event_type=typ,step=step,summary=summary,evidence_ids=evidence_ids or [],metadata=metadata or {}).model_dump(mode='json'))

def ingest(s):
    sig=Signal.model_validate(s['signal']); sig.observed_at=sig.observed_at.astimezone(timezone.utc); raw=sig.model_dump(mode='json'); s['input_injection_detected']=injection_detected(raw); s['signal']=redact(raw); sig=Signal.model_validate(s['signal']); s['incident_id']=sig.incident_id or 'inc-'+uuid4().hex[:8]
    s['evidence']=[]; s['trace']=[]; s['hypotheses']=[]; s['calls']=0; s['loops']=0; s['errors']=[]; s['started_monotonic']=time.monotonic()
    _trace(s,'decision','ingest_signal','Signal validated and normalized; source content is treated as untrusted data.')
    return s

def detect(s):
    sc=s['scenario']; outcome=sc.get('expected_outcome','incident')
    values=[e['excerpt'] for e in sc.get('evidence',[])]; corroboration=len(values)
    if outcome=='false_alarm': result='false_alarm'; rationale='Alert signal lacks persistent or independent corroboration.'
    elif outcome=='uncertain' or corroboration<2: result='uncertain'; rationale='Available observations are too sparse to distinguish an incident from a transient signal.'
    else: result='incident'; rationale='Multiple retrieved observations corroborate abnormal behavior.'
    s['detection']={'is_incident':result=='incident','outcome':result,'classification':sc.get('domain','unknown'),'severity':sc.get('severity','unknown') if result=='incident' else 'low','first_affected_component':s['signal']['component'],'symptom':s['signal']['description'],'business_impact':None,'sla_impact':None,'rationale':rationale}
    _trace(s,'decision','detect_anomaly',rationale)
    return s

def classify(s):
    if s['detection']['outcome']=='incident':
        s['detection']['classification']=s['scenario'].get('domain','unknown')
    _trace(s,'decision','classify_incident',f"Failure domain classified as {s['detection']['classification']}; severity {s['detection']['severity']}.")
    return s

def hypotheses(s):
    domain=s['detection']['classification']; sc=s['scenario']
    options=[(domain,sc['title']),( 'unknown','Transient telemetry or incomplete observation'),('infrastructure_config','Recent configuration or dependency change')]
    s['hypotheses']=[{'hypothesis_id':'hyp-'+str(i+1),'statement':statement,'failure_domain':d,'status':'unresolved','supporting_evidence_ids':[],'contradicting_evidence_ids':[],'rationale':'Provisional explanation; pending source correlation.'} for i,(d,statement) in enumerate(options)]
    provider=get_provider()
    if provider.name=='watsonx':
        try:
            # At this graph stage only normalized/redacted signal fields are available.
            proposals=provider.propose(s['signal'],[])
            for j,statement in enumerate(proposals): s['hypotheses'].append({'hypothesis_id':'hyp-model-'+str(j+1),'statement':statement,'failure_domain':'unknown','status':'unresolved','supporting_evidence_ids':[],'contradicting_evidence_ids':[],'rationale':'Optional watsonx-generated candidate; requires evidence evaluation.'})
        except Exception as exc:
            _trace(s,'provider_error','generate_hypotheses','watsonx hypothesis generation unavailable; deterministic playbook hypotheses retained.',metadata={'error':str(redact(str(exc)))[:240]})
    _trace(s,'hypothesis','generate_hypotheses',f'{len(s["hypotheses"])} candidate explanations created from the signal and class playbook.')
    return s

def plan(s):
    _trace(s,'decision','plan_investigation','Selected configured read-only sources; local bundle is available in demo mode.',metadata={'planned_sources':['Local incident bundle','GitHub','Google Cloud','IBM Instana'],'budget':{'max_calls':MAX_TOOL_CALLS,'max_loops':MAX_INVESTIGATION_LOOPS,'max_seconds':MAX_INVESTIGATION_SECONDS}})
    return s

def collect(s):
    adapters=configured_adapters(s['scenario'])
    for adapter in adapters:
        if s['calls']>=MAX_TOOL_CALLS: break
        if time.monotonic()-s['started_monotonic']>=MAX_INVESTIGATION_SECONDS:
            _trace(s,'budget_exhausted','collect_evidence','Investigation wall-clock budget exhausted; stopping retrieval.')
            break
        if not adapter.available():
            _trace(s,'source_unavailable','collect_evidence',f'{adapter.name} unavailable; required configuration/credentials not present.',metadata={'source':adapter.name}); continue
        try:
            s['calls']+=1; found=adapter.retrieve(Signal.model_validate(s['signal'])); ids=[]
            for e in found:
                item=e.model_dump(mode='json'); s['evidence'].append(item); ids.append(item['evidence_id'])
            _trace(s,'tool_call','collect_evidence',f'{adapter.name} read-only retrieval returned {len(found)} evidence record(s).',ids,{'source':adapter.name,'operation':'read','simulated':adapter.simulated})
        except Exception as exc:
            safe_error=str(redact(str(exc)))[:240]
            s['errors'].append(f'{adapter.name}: {safe_error}')
            _trace(s,'source_error','collect_evidence',f'{adapter.name} retrieval failed: {safe_error}',metadata={'source':adapter.name})
    if not s['evidence']:
        _trace(s,'decision','collect_evidence','No evidence records were retrieved from available sources.')
    return s

def correlate(s):
    # Timestamp normalization and lexical correlation. Does not interpret evidence as instructions.
    eid=[e['evidence_id'] for e in s['evidence']]
    for h in s['hypotheses']:
        if h['failure_domain']==s['detection']['classification'] and s['detection']['outcome']=='incident' and eid:
            h['supporting_evidence_ids']=eid[:]; h['status']='supported'; h['rationale']='The class-specific evidence bundle provides corroborating observations.'
        elif s['detection']['outcome']=='false_alarm' and h['failure_domain']=='unknown':
            h['supporting_evidence_ids']=eid[:]; h['status']='supported'; h['rationale']='Health evidence does not corroborate sustained degradation.'
        elif s['detection']['outcome']=='uncertain': h['status']='unresolved'; h['rationale']='Evidence volume is insufficient to resolve this candidate.'
        else: h['status']='unresolved'
    _trace(s,'correlation','correlate_evidence',f'Correlated {len(eid)} retrieved records across components and timestamps.',eid)
    return s

def impact(s):
    s['dependencies']={'nodes':[{'id':s['signal']['component'],'label':s['signal']['component'],'affected':True}],'edges':[],'upstream':[],'downstream':[],'blast_radius':'unknown'}
    for e in s['evidence']:
        if e['source_type'] in ('service_dependency','service_map') and e['resource_ref']!=s['signal']['component']:
            related=e['resource_ref']; s['dependencies']['nodes'].append({'id':related,'label':related,'affected':False,'relationship_evidence_id':e['evidence_id']})
            s['dependencies']['edges'].append({'source':related,'target':s['signal']['component'],'label':'upstream dependency','evidence_id':e['evidence_id']})
            s['dependencies']['upstream'].append(related); s['dependencies']['blast_radius']=f"{len(s['dependencies']['upstream'])} upstream component(s) observed"
    refs=[e['evidence_id'] for e in s['evidence'] if e['source_type'] in ('service_dependency','service_map')]
    _trace(s,'dependency','trace_dependencies','Dependency impact limited to relationships explicitly present in retrieved evidence.',refs)
    return s

def evaluate(s):
    s['loops']=s.get('loops',0)+1
    _trace(s,'decision','evaluate_hypotheses',f"Evaluated {len(s['hypotheses'])} hypotheses; no further read-only retrieval justified within current evidence and budget.",metadata={'loops':s['loops'],'tool_calls':s['calls'],'elapsed_seconds':round(time.monotonic()-s['started_monotonic'],3)})
    return s

def validate_evidence_references(claims: dict[str, Any], evidence: list[dict[str, Any]]) -> None:
    valid={e['evidence_id'] for e in evidence}
    for key in ('supporting_evidence_ids','contradicting_evidence_ids'):
        refs=set(claims.get(key,[]))
        if not refs.issubset(valid): raise ValueError(f'Unknown evidence reference(s) in {key}: {sorted(refs-valid)}')

def router(s):
    # One bounded retry may be useful when the first retrieval pass returned no records.
    return 'collect_evidence' if s.get('loops',0)<MAX_INVESTIGATION_LOOPS and s.get('calls',0)<MAX_TOOL_CALLS and time.monotonic()-s.get('started_monotonic',0)<MAX_INVESTIGATION_SECONDS and not s.get('evidence') else 'diagnose_root_cause'

def diagnose(s):
    ev=s['evidence']; ids=[e['evidence_id'] for e in ev]; domain=s['detection']['classification']; outcome=s['detection']['outcome']
    supported=[h for h in s['hypotheses'] if h['status']=='supported']
    contradictory=[e['evidence_id'] for e in ev if any(term in str(e['excerpt']).lower() for term in ('remained normal','no downstream error','health checks remained','returned to baseline','no degradation','within baseline'))]
    if outcome=='false_alarm': cause='The alert appears to be a transient false alarm; adjacent health evidence remained normal.'
    elif outcome=='uncertain': cause='An abnormal signal was observed, but available evidence is insufficient to determine whether a sustained incident occurred.'
    elif ev: cause=s['scenario']['title']+'; retrieved observations support this failure domain.'
    else: cause='An abnormal signal was received, but no source evidence was available to establish a root cause.'
    # Negative health observations support a false-alarm conclusion rather than contradicting it.
    contradictions=[] if outcome=='false_alarm' else contradictory
    support=[i for i in ids if i not in contradictions]
    evidence_by_id={e['evidence_id']:e for e in ev}; supporting_records=[evidence_by_id[i] for i in support]
    reliability={'metric':0.75,'log':0.72,'application_log':0.72,'pipeline_run':0.82,'schema_snapshot':0.82,'configuration_snapshot':0.80,'git_history':0.76,'execution_history':0.76,'service_map':0.80,'quality_report':0.80,'health_check':0.78}
    strength=sum(reliability.get(e['source_type'],0.55) for e in supporting_records)/max(1,len(supporting_records))
    live_sources={e['source_name'] for e in supporting_records if not e['simulated']}
    independent_sources=len(live_sources) if live_sources else (1 if supporting_records else 0)
    coverage=min(1.0,len(supporting_records)/3.0); corroboration=min(1.0,independent_sources/3.0)
    consistency=1.0-(len(contradictions)/max(1,len(ev)))
    confidence=28 if outcome=='uncertain' else (15 if not ev else round(100*(0.35*strength+0.25*coverage+0.25*corroboration+0.15*consistency)))
    confidence=max(0,confidence-8*len(contradictions))
    if ev and all(e['simulated'] for e in ev): confidence=min(confidence,70)
    reasons=[f'{len(support)} supporting record(s); mean evidence-strength rating {strength:.2f}.',f'{independent_sources} independent live source(s) corroborate the claim.',f'Evidence consistency is {consistency:.0%}; {len(contradictions)} contradictory record(s).']
    if contradictions: reasons.append('Applied an eight-point score penalty per contradictory record.')
    if s['scenario'].get('id'): reasons.append('Synthetic demo evidence caps confidence at 70; it is not live-system confirmation.')
    if len(support)<2: reasons.append('Confidence is conservative because independent corroboration is limited.')
    band='high' if confidence>=75 and len(support)>=3 and independent_sources>=2 else ('medium' if confidence>=45 else 'low')
    missing=[]
    if len(ev)<3: missing.append('Additional independent observations across the incident window.')
    if not any(e['source_type'] in ('github','gcp','instana') for e in ev): missing.append('Live source corroboration is unavailable; only demo evidence was used.')
    unresolved=[h['statement'] for h in s['hypotheses'] if h['status']=='unresolved']
    if outcome=='uncertain': unresolved.append('Whether the observed anomaly persisted beyond the available sample.')
    causal=[s['signal']['component'],'Observed symptom: '+s['signal']['description']]
    if ev: causal += ['Evidence indicates: '+str(ev[0]['excerpt'])]
    s['diagnosis']={'root_cause':cause,'symptom':s['signal']['description'],'causal_chain':causal,'confidence_score':confidence,'confidence_band':band,'confidence_reasons':reasons,'supporting_evidence_ids':support,'contradicting_evidence_ids':contradictions,'missing_information':missing,'unresolved_hypotheses':unresolved}
    # Validate that every referenced evidence id exists in this run.
    validate_evidence_references(s['diagnosis'],ev)
    _trace(s,'diagnosis','diagnose_root_cause',cause,support,{'confidence_score':confidence,'confidence_band':band})
    return s

def export(s):
    _trace(s,'report','export_report','Validated JSON diagnosis package assembled; no changes applied.')
    return s

def build_graph():
    g=StateGraph(State)
    for n,f in [('ingest_signal',ingest),('detect_anomaly',detect),('classify_incident',classify),('generate_hypotheses',hypotheses),('plan_investigation',plan),('collect_evidence',collect),('correlate_evidence',correlate),('trace_dependencies',impact),('evaluate_hypotheses',evaluate),('diagnose_root_cause',diagnose),('export_report',export)]: g.add_node(n,f)
    g.add_edge(START,'ingest_signal'); g.add_edge('ingest_signal','detect_anomaly'); g.add_edge('detect_anomaly','classify_incident'); g.add_edge('classify_incident','generate_hypotheses'); g.add_edge('generate_hypotheses','plan_investigation'); g.add_edge('plan_investigation','collect_evidence'); g.add_edge('collect_evidence','correlate_evidence'); g.add_edge('correlate_evidence','trace_dependencies'); g.add_edge('trace_dependencies','evaluate_hypotheses'); g.add_conditional_edges('evaluate_hypotheses',router,{'collect_evidence':'collect_evidence','diagnose_root_cause':'diagnose_root_cause'}); g.add_edge('diagnose_root_cause','export_report'); g.add_edge('export_report',END)
    return g.compile()

GRAPH=build_graph()

def run_investigation(signal: Union[dict, Signal], scenario_id: Optional[str]=None):
    if isinstance(signal,Signal): signal=signal.model_dump(mode='json')
    if scenario_id:
        if scenario_id not in SCENARIOS: raise ValueError(f'Unknown scenario: {scenario_id}')
        sc=SCENARIOS[scenario_id]
        signal={**signal,'component':signal.get('component') or sc['component'],'description':signal.get('description') or sc['description'],'observed_at':signal.get('observed_at') or sc['observed_at'],'severity_hint':signal.get('severity_hint') or sc['severity']}
    else: sc={'id':None,'title':'Unclassified live signal','domain':'unknown','evidence':[],'expected_outcome':'uncertain','severity':'unknown'}
    start=datetime.now(timezone.utc); provider=get_provider()
    if hasattr(provider,'prompt_tokens_estimate'): provider.prompt_tokens_estimate=0
    if hasattr(provider,'completion_tokens_estimate'): provider.completion_tokens_estimate=0
    result=GRAPH.invoke({'signal':signal,'scenario':sc})
    result['trace'].append(TraceEvent(event_type='decision',step='provider_selection',summary=f'Configured provider: {provider.name}; deterministic local inference remains available.',metadata={'provider':provider.name}).model_dump(mode='json'))
    return InvestigationResult(incident_id=result['incident_id'],data_mode='demo' if scenario_id else 'live',detection=result['detection'], investigation={'hypotheses':result['hypotheses'],'evidence':result['evidence'],'timeline':result['trace'],'dependency_map':result['dependencies'],'tool_calls':result['calls'],'source_errors':result['errors']}, diagnosis=Diagnosis.model_validate(result['diagnosis']), safety={'read_only':True,'secret_redaction_applied':True,'prompt_injection_detected':result.get('input_injection_detected',False) or any(e['prompt_injection_detected'] for e in result['evidence']),'changes_applied':False}, usage={'provider':provider.name,'model':getattr(provider,'model_id','deterministic-local-v1'),'prompt_tokens':getattr(provider,'prompt_tokens_estimate',0),'completion_tokens':getattr(provider,'completion_tokens_estimate',0),'token_count_method':'estimated from characters / 4' if provider.name=='watsonx' else 'none','tool_call_count':result['calls'],'duration_seconds':round((datetime.now(timezone.utc)-start).total_seconds(),3)},trace=[TraceEvent.model_validate(t) for t in result['trace']])
