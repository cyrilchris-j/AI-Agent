from datetime import datetime, timezone, timedelta

NOW=datetime(2026,12,19,12,0,tzinfo=timezone.utc)
PLAYBOOKS={
 'pipeline':('data_pipeline','Scheduled pipeline execution failed',[
  ('execution','pipeline_run','Latest run status: FAILED; task stopped at extract stage; retry count exceeded.'),
  ('logs','application_log','Worker exited after upstream read timeout; run_id=run-demo-42.'),
  ('metrics','metric','Successful row throughput fell to 0 while queue depth rose above baseline.'),
  ('history','execution_history','Previous run succeeded; failure began after upstream latency increased.')]),
 'schema':('schema_contract','Incoming schema differs from the published contract',[
  ('schema','schema_snapshot','Observed field customer_ref is STRING; contract expects INTEGER. New nullable field source_region is present.'),
  ('pipeline','pipeline_log','Contract validation rejected batch at schema compatibility check.'),
  ('history','change_history','Schema snapshot changed shortly before the first rejected batch.')]),
 'sql':('sql_transformation','Transformation query failed during execution',[
  ('query','query_log','Compilation error: selected column is not grouped or aggregated.'),
  ('execution','pipeline_run','Transform task failed; downstream materialization did not start.'),
  ('change','git_history','A transformation change was recorded shortly before the failing run.')]),
 'gcp':('gcp_service','Cloud service availability signal degraded',[
  ('monitoring','metric','Request error ratio increased and service availability dropped below its recent baseline.'),
  ('logging','cloud_log','Requests to the configured storage service returned elevated 503 responses.'),
  ('dependency','service_map','The affected job depends on the storage service.')]),
 'auth':('auth_connectivity','Connection attempts are being rejected',[
  ('logs','application_log','Repeated 403 responses from upstream; connection could not be authorized.'),
  ('config','configuration_snapshot','Configured workload identity binding does not include the required read role.'),
  ('history','change_history','Identity configuration changed before authentication failures began.')]),
 'infra':('infrastructure_config','Runtime behavior changed after configuration update',[
  ('config','configuration_snapshot','Worker memory limit was reduced compared with the prior snapshot.'),
  ('logs','application_log','Worker process terminated after memory pressure warning.'),
  ('history','change_history','Runtime configuration was updated shortly before the first termination.')]),
 'api':('api_dependency','Upstream API requests are failing or throttled',[
  ('logs','application_log','Upstream API returned HTTP 429; retry-after responses increased.'),
  ('metrics','metric','Request latency and retry count increased while successful responses decreased.'),
  ('dependency','service_map','Affected component depends on the upstream API.')]),
 'quality':('data_quality','Incoming records violate expected quality checks',[
  ('quality','quality_report','Null rate in a required field rose above the configured quality threshold.'),
  ('source','source_snapshot','The latest source batch contains a higher share of incomplete records.'),
  ('pipeline','pipeline_log','Quality gate stopped publication after validation.')]),
 'code':('application_code','Application behavior regressed after code change',[
  ('logs','application_log','Unhandled type conversion exception occurred in the request processing path.'),
  ('history','git_history','A code revision was deployed shortly before the first observed exception.'),
  ('metrics','metric','Error rate increased after the revision; request volume stayed near baseline.')]),
 'false_alarm':('unknown','Metric alert triggered without corroborating service degradation',[
  ('metrics','metric','One sampled latency value briefly exceeded its threshold; subsequent samples returned to baseline.'),
  ('health','health_check','Service health checks remained successful throughout the observation window.')]),
 'uncertain':('unknown','Anomaly observed but available evidence is insufficient',[
  ('metrics','metric','One isolated metric sample differs from baseline; no adjacent samples are available.')]),
}
SCENARIOS={}
for key,(domain,title,records) in PLAYBOOKS.items():
    component={'pipeline':'orders-ingest','schema':'customer-events','sql':'daily-transform','gcp':'warehouse-export','auth':'identity-connector','infra':'stream-worker','api':'enrichment-client','quality':'customer-source','code':'event-api','false_alarm':'edge-gateway','uncertain':'unknown-service'}[key]
    evidence=[]
    for i,(src,typ,excerpt) in enumerate(records):
        resource=('storage-service' if key=='gcp' and typ=='service_map' else ('upstream-api' if key=='api' and typ=='service_map' else component))
        evidence.append({'source':src,'type':typ,'resource':resource,'excerpt':excerpt,'timestamp':(NOW-timedelta(minutes=(len(records)-i)*4)).isoformat()})
    SCENARIOS[key]={'id':key,'title':title,'domain':domain,'component':component,'observed_at':NOW.isoformat(),'description':title+'. Synthetic practice evidence for an advisor-only investigation.','severity':'high' if key not in ('false_alarm','uncertain') else 'low','evidence':evidence,'expected_outcome':'false_alarm' if key=='false_alarm' else ('uncertain' if key=='uncertain' else 'incident')}

def list_scenarios(): return [{'id':k,'title':v['title'],'failure_domain':v['domain'],'component':v['component'],'data_mode':'demo'} for k,v in SCENARIOS.items()]
