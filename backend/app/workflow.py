"""LangGraph Level 2 incident investigation workflow (strictly read-only, advisor-only)."""
from datetime import datetime, timezone
import os
import sys
import copy
from contextvars import ContextVar
from .sources import read_platform, reachable
from .safety import validate_document, validate_approval_package_schema
from .investigator import is_error_record, excerpt_text
from .adapters import LocalBundleAdapter, UrlProbeAdapter
import time
from typing import Any, Optional, TypedDict, Union
from uuid import uuid4
from langgraph.graph import END, START, StateGraph

from .investigator import (
    assemble_approval_package,
    assess_triage,
    build_candidate_hypotheses,
    build_diagnosis_payload,
    build_remediation_recommendation,
    build_risk_assessment,
    build_validation_and_rollback,
    deduplicate_alerts,
    evaluate_hypotheses_against_evidence,
    score_domains,
)
from .models import (
    ApprovalDecisionRecord,
    Diagnosis,
    IncidentBundle,
    InvestigationResult,
    RemediationRecommendation,
    RiskAssessment,
    RollbackDetails,
    Signal,
    TraceEvent,
    ValidationDetails,
)
from .providers import get_provider
from .safety import (
    assert_no_execution_allowed,
    digest,
    injection_detected,
    redact,
    strip_answer_keys,
    validate_public_http_url,
)
from .scenarios import bundle_to_evidence_records, get_agent_bundle_for_scenario

MAX_TOOL_CALLS = max(1, int(os.getenv('MAX_TOOL_CALLS', '10')))
MAX_INVESTIGATION_LOOPS = max(0, int(os.getenv('MAX_INVESTIGATION_LOOPS', '2')))
MAX_INVESTIGATION_SECONDS = max(1, int(os.getenv('MAX_INVESTIGATION_SECONDS', '60')))


_provider = ContextVar('investigation_provider')


def signal_summary(signal):
    return {k: signal[k] for k in ('title', 'component', 'observed_at', 'description', 'metric', 'value', 'baseline', 'source', 'investigation_notes') if signal.get(k) is not None}


class State(TypedDict, total=False):
    signal: dict
    scenario: dict
    bundle: dict
    incident_id: str
    bundle_checksum: str
    input_injection_detected: bool
    deduplication: dict
    evidence: list
    trace: list
    hypotheses: list
    domain_scores: dict
    ai_analysis: dict
    calls: int
    loops: int
    started_monotonic: float
    planned_tools: list
    detection: dict
    diagnosis: dict
    dependencies: dict
    remediation: dict
    risk_assessment: dict
    validation_plan: dict
    rollback_plan: dict
    approval_package: dict
    errors: list
    current_confidence: int
    scoped_ids: list


def _trace(
    s: State,
    typ: str,
    step: str,
    summary: str,
    evidence_ids: Optional[list[str]] = None,
    metadata: Optional[dict[str, Any]] = None,
    tool_or_source: Optional[str] = None,
    operation: Optional[str] = None,
    confidence_before: Optional[int] = None,
    confidence_after: Optional[int] = None,
    hypotheses_updated: Optional[list[str]] = None,
    missing_evidence: Optional[list[str]] = None,
) -> None:
    s.setdefault('trace', []).append(
        TraceEvent(
            event_type=typ,
            step=step,
            summary=summary,
            evidence_ids=evidence_ids or [],
            tool_or_source=tool_or_source,
            operation=operation,
            confidence_before=confidence_before,
            confidence_after=confidence_after,
            hypotheses_updated=hypotheses_updated or [],
            missing_evidence=missing_evidence or [],
            metadata=metadata or {},
        ).model_dump(mode='json')
    )


def ingest(s: State) -> State:
    assert_no_execution_allowed('investigate')
    sig = Signal.model_validate(s['signal'])
    if not sig.observed_at.tzinfo:
        sig.observed_at = sig.observed_at.replace(tzinfo=timezone.utc)
    sig.observed_at = sig.observed_at.astimezone(timezone.utc)
    raw_sig = strip_answer_keys(sig.model_dump(mode='json'))
    raw_bundle = strip_answer_keys(s.get('bundle') or {})
    s['input_injection_detected'] = injection_detected(raw_sig) or injection_detected(raw_bundle)
    s['signal'] = redact(raw_sig)
    s['bundle'] = redact(raw_bundle)
    s['bundle_checksum'] = digest({'signal': s['signal'], 'bundle': s['bundle']})
    sig = Signal.model_validate(s['signal'])
    s['incident_id'] = 'inc-' + uuid4().hex[:12]
    s['evidence'] = []
    s['trace'] = []
    s['hypotheses'] = []
    s['domain_scores'] = {}
    s['calls'] = 0
    s['loops'] = 0
    s['errors'] = []
    s['current_confidence'] = 0
    s['planned_tools'] = []
    s.setdefault('started_monotonic', time.monotonic())
    if s['input_injection_detected']:
        _trace(s, 'safety', 'quarantine_input', 'Suspicious instruction detected in untrusted input. External model calls suppressed.')
    s['deduplication'] = deduplicate_alerts(s['signal'], s['bundle'])
    dedup = s['deduplication']
    dup_note = (
        f" Detected {dedup['duplicate_count']} duplicate alert(s)."
        if dedup.get('duplicate_count')
        else ''
    )
    _trace(
        s,
        'decision',
        'ingest_signal',
        f'Signal and telemetry bundle validated, redacted, and checksummed ({s["bundle_checksum"][:12]}); source content treated as untrusted data.{dup_note}',
        tool_or_source='input_validator',
        operation='validate_and_redact',
        metadata={'bundle_checksum': s['bundle_checksum'], 'deduplication': dedup},
    )
    return s


def detect(s: State) -> State:
    # Preliminary detection from signal + inline alerts/metrics before external retrieval
    prelim_scores = score_domains([], s['signal'])
    s['domain_scores'] = prelim_scores
    dedup = s.get('deduplication', {})
    comp = s['signal'].get('component', 'unknown')
    s['detection'] = {
        'is_incident': False,
        'outcome': 'uncertain',
        'classification': 'unknown',
        'severity': s['signal'].get('severity_hint') or 'low',
        'first_affected_component': comp,
        'symptom': s['signal'].get('description') or s['signal'].get('title', ''),
        'business_impact': None,
        'sla_impact': None,
        'rationale': f'Initial signal intake recorded ({dedup.get("unique_alerts", 0)} unique alert(s)); awaiting read-only evidence collection.',
    }
    _trace(
        s,
        'decision',
        'detect_anomaly',
        s['detection']['rationale'],
        tool_or_source='anomaly_detector',
        operation='initial_triage',
        metadata={'deduplication': dedup},
    )
    return s


def hypotheses_node(s: State) -> State:
    provider = _provider.get()
    proposals: list[str] = []
    if provider.name != 'mock' and not s['input_injection_detected']:
        try:
            proposals = provider.propose(signal_summary(s['signal']), [])
        except Exception as exc:
            provider.provider_errors.append(f'Hypothesis generation unavailable ({type(exc).__name__})')
        _trace(s, 'model_call', 'propose_hypotheses', f'{len(proposals)} candidate explanations returned. Only local read tools may test them.',
               tool_or_source=provider.name, metadata={'errors': list(provider.provider_errors)})
    s['hypotheses'] = build_candidate_hypotheses(s['signal'], s.get('domain_scores', {}), proposals)
    _trace(
        s,
        'hypothesis',
        'generate_hypotheses',
        f'{len(s["hypotheses"])} candidate root-cause hypotheses opened from observed symptoms.',
        hypotheses_updated=[h['hypothesis_id'] for h in s['hypotheses']],
        tool_or_source=provider.name,
        operation='open_hypotheses',
    )
    return s


READ_ONLY_TOOL_GROUPS: dict[str, set[str]] = {
    'inspect_logs': {'application_log', 'cloud_log', 'pipeline_log', 'query_log', 'log', 'event'},
    'query_alerts_and_metrics': {'metric', 'pipeline_run', 'quality_report', 'source_snapshot', 'health', 'health_check'},
    'inspect_execution_history': {'execution_history', 'git_history', 'change_history'},
    'inspect_dependencies': {'service_map', 'service_dependency'},
    'inspect_configs_and_code': {'configuration_snapshot', 'schema_snapshot', 'sql_artifact', 'code_snippet'},
}

TOOL_OPERATIONS: dict[str, str] = {
    'inspect_logs': 'read_telemetry_logs',
    'query_alerts_and_metrics': 'read_metrics_and_runs',
    'inspect_execution_history': 'read_execution_and_change_history',
    'inspect_dependencies': 'read_dependency_topology',
    'inspect_configs_and_code': 'read_config_and_code_artifacts',
    'probe_live_endpoint': 'read_http_get_probe',
}


def plan(s: State) -> State:
    stage0_types = {
        item.get('type', 'log')
        for item in s['scenario'].get('evidence', [])
        if item.get('stage', 'telemetry') == 'telemetry'
    }
    planned = ['inspect_logs', 'query_alerts_and_metrics']
    if stage0_types & READ_ONLY_TOOL_GROUPS['inspect_execution_history']:
        planned.append('inspect_execution_history')
    if stage0_types & READ_ONLY_TOOL_GROUPS['inspect_dependencies']:
        planned.append('inspect_dependencies')
    if s['scenario'].get('target_url'):
        planned.append('probe_live_endpoint')
    if 'inspect_logs' in planned and any('metric' in h['statement'].lower() or 'latency' in h['statement'].lower()
                                         for h in s['hypotheses'] if h['hypothesis_id'].startswith('hyp-model-')):
        planned[:2] = ['query_alerts_and_metrics', 'inspect_logs']
    if s['scenario'].get('platform'):
        planned = ['inspect_dependencies', 'inspect_logs', 'query_alerts_and_metrics']
    elif not stage0_types:
        planned = ['probe_live_endpoint'] if s['scenario'].get('target_url') else []
    elif stage0_types <= READ_ONLY_TOOL_GROUPS['query_alerts_and_metrics']:
        planned.remove('inspect_logs')
    s['planned_tools'] = planned

    open_hyps = [h['hypothesis_id'] for h in s.get('hypotheses', []) if h.get('status') in ('open', 'unresolved', None)]
    _trace(
        s,
        'decision',
        'plan_investigation',
        f'Planned bounded read-only Pass 1 tools ({", ".join(planned)}) for open hypotheses {", ".join(open_hyps) or "initial triage"}.',
        tool_or_source='investigation_planner',
        operation='select_readonly_tools',
        metadata={
            'planned_tools': planned,
            'open_hypotheses': open_hyps,
            'budget': {
                'max_calls': MAX_TOOL_CALLS,
                'max_loops': MAX_INVESTIGATION_LOOPS,
                'max_seconds': MAX_INVESTIGATION_SECONDS,
            },
        },
    )
    return s


def collect(s: State) -> State:
    loop_num = s.get('loops', 0)
    stage = 'telemetry' if loop_num == 0 else 'artifacts'
    seen = {e['content_hash'] for e in s['evidence']}
    signal = Signal.model_validate(s['signal'])
    sc = s['scenario']
    for tool in s['planned_tools']:
        if s['calls'] >= MAX_TOOL_CALLS or time.monotonic() - s['started_monotonic'] >= MAX_INVESTIGATION_SECONDS:
            _trace(s, 'budget_exhausted', 'collect_evidence', 'Tool or time limit reached before completing the plan.')
            break
        s['calls'] += 1
        scope = []
        try:
            if sc.get('platform'):
                found, scope = read_platform(tool, signal, s['evidence'])
                source = 'platform snapshot'
            elif tool == 'probe_live_endpoint':
                found = UrlProbeAdapter().retrieve(signal, stage)
                source = 'HTTP GET'
            else:
                # Filter the index before opening records. Unknown types use the generic reader.
                selected = []
                for record in sc['evidence']:
                    if record.get('stage', 'telemetry') != stage:
                        continue
                    kind = record.get('type', 'log')
                    reader = next((name for name in s['planned_tools'] if kind in READ_ONLY_TOOL_GROUPS.get(name, set())),
                                  'inspect_configs_and_code' if loop_num else 'inspect_logs')
                    if reader == tool:
                        selected.append(record)
                found = LocalBundleAdapter({**sc, 'evidence': selected}).retrieve(signal, stage)
                source = 'bundle'
            ids = []
            for ev in found:
                if ev.content_hash in seen:
                    continue
                seen.add(ev.content_hash)
                ids.append(ev.evidence_id)
                if ev.prompt_injection_detected:
                    s['input_injection_detected'] = True
                    _trace(s, 'safety', 'quarantine_record', 'Suspicious instruction quarantined from analysis and model input.', [ev.evidence_id])
                    ev.excerpt = '[Quarantined untrusted instruction]'
                    ev.source_name, ev.resource_ref, ev.source_reference = 'quarantine', 'unknown', None
                    ev.source_type = 'quarantined'
                s['evidence'].append(ev.model_dump(mode='json'))
            _trace(s, 'tool_call', 'collect_evidence', f'{tool} returned {len(ids)} records from {source}.', ids,
                   tool_or_source=tool, operation=TOOL_OPERATIONS[tool],
                   metadata={'adapter': source, 'tool': tool, 'stage': stage, 'operation': 'read', 'scope': scope})
        except (ValueError, TypeError, OSError, AttributeError, KeyError) as exc:
            error = f'{tool} unavailable ({type(exc).__name__})'
            s['errors'].append(error)
            _trace(s, 'source_error', 'collect_evidence', error, tool_or_source=tool)
    if not s['evidence']:
        _trace(
            s,
            'decision',
            'collect_evidence',
            'No evidence records were retrieved from available sources.',
            missing_evidence=['No telemetry or artifact records retrieved from any configured source.'],
        )
    return s


def correlate(s: State) -> State:
    ev = [e for e in s['evidence'] if not e['prompt_injection_detected']]
    prev_conf = s.get('current_confidence', 0)
    # Disconnected failures remain visible in the evidence register but cannot win diagnosis.
    comp = s['signal']['component']
    links = [e['excerpt'] for e in ev if e['source_type'] == 'service_map' and isinstance(e['excerpt'], dict)
             and isinstance(e['excerpt'].get('source'), str) and isinstance(e['excerpt'].get('target'), str)]
    if links and any(comp in (link['source'], link['target']) for link in links):
        related = {comp, *reachable(comp, links, reverse=True), *reachable(comp, links)}
        ev = [e for e in ev if e['resource_ref'] in related or e['source_type'] == 'service_map']
    s['scoped_ids'] = [e['evidence_id'] for e in ev]
    scores = score_domains(ev, {})
    s['domain_scores'] = scores
    s['detection'] = assess_triage(ev, s['signal'], s.get('bundle', {}), scores)

    # Refresh hypotheses if we discovered a stronger domain during retrieval that wasn't initially opened
    known_domains = {h['failure_domain'] for h in s['hypotheses']}
    top_dom = s['detection']['classification']
    if top_dom != 'unknown' and top_dom not in known_domains:
        for h in build_candidate_hypotheses(s['signal'], scores, []):
            if h['failure_domain'] not in known_domains:
                h['hypothesis_id'] = f"hyp-{len(s['hypotheses']) + 1}"
                s['hypotheses'].append(h)
                known_domains.add(h['failure_domain'])
    s['hypotheses'] = evaluate_hypotheses_against_evidence(s['hypotheses'], ev, s['detection'], scores)

    est_conf = 28 if s['detection']['outcome'] == 'uncertain' else (15 if not ev else min(70, 35 + len(ev) * 10))
    s['current_confidence'] = est_conf
    eid = [e['evidence_id'] for e in ev]
    _trace(
        s,
        'correlation',
        'correlate_evidence',
        f"Correlated {len(eid)} record(s); triage={s['detection']['outcome']}, domain={s['detection']['classification']}, severity={s['detection']['severity']}.",
        eid,
        tool_or_source='correlation_engine',
        operation='correlate_and_score',
        confidence_before=prev_conf,
        confidence_after=est_conf,
        hypotheses_updated=[f"{h['hypothesis_id']}:{h['status']}" for h in s['hypotheses']],
        metadata={'domain_scores': scores},
    )
    return s


def scoped(s: State):
    valid = set(s['scoped_ids'])
    return [e for e in s['evidence'] if e['evidence_id'] in valid]


def impact(s: State) -> State:
    comp = s['signal'].get('component', 'unknown')
    nodes: dict[str, dict[str, Any]] = {comp: {'id': comp, 'label': comp, 'affected': True, 'role': 'primary'}}
    edges: list[dict[str, Any]] = []
    upstream: list[str] = []
    downstream: list[str] = []
    refs: list[str] = []

    for e in s['evidence']:
        ex = e.get('excerpt')
        if e.get('source_type') in ('service_dependency', 'service_map'):
            refs.append(e['evidence_id'])
            if isinstance(ex, dict) and ex.get('source') and ex.get('target'):
                src, tgt = str(ex['source']), str(ex['target'])
                rel = str(ex.get('relationship', 'dependency'))
                for node_id in (src, tgt):
                    if node_id not in nodes:
                        nodes[node_id] = {
                            'id': node_id,
                            'label': node_id,
                            'affected': node_id == comp,
                            'role': 'upstream' if tgt == comp else ('downstream' if src == comp else 'related'),
                            'relationship_evidence_id': e['evidence_id'],
                        }
                edges.append({'source': src, 'target': tgt, 'label': rel, 'evidence_id': e['evidence_id']})
                if tgt == comp and src != comp and src not in upstream:
                    upstream.append(src)
                if src == comp and tgt != comp and tgt not in downstream:
                    downstream.append(tgt)
            elif e.get('resource_ref') and e['resource_ref'] != comp:
                related = e['resource_ref']
                if related not in nodes:
                    nodes[related] = {
                        'id': related,
                        'label': related,
                        'affected': False,
                        'role': 'upstream',
                        'relationship_evidence_id': e['evidence_id'],
                    }
                edges.append({'source': related, 'target': comp, 'label': 'upstream dependency', 'evidence_id': e['evidence_id']})
                if related not in upstream:
                    upstream.append(related)

    upstream = reachable(comp, edges, reverse=True)
    downstream = reachable(comp, edges)
    observed = {e['resource_ref'] for e in scoped(s) if is_error_record(e)}
    origins = [e for e in scoped(s) if e['resource_ref'] in [comp, *upstream] and is_error_record(e)]
    domain = s['detection']['classification']
    def rank(e):
        score = score_domains([e], {}).get(domain, 0)
        return (-score, e.get('event_timestamp') or '~')
    origin = min(origins, key=rank)['resource_ref'] if origins else comp
    s['detection']['origin_component'] = origin
    exposed = reachable(origin, edges)
    related = {comp, *upstream, *downstream, *exposed}
    for node_id, node in nodes.items():
        node['affected'] = node_id in observed
        node['role'] = ('primary' if node_id == comp else 'upstream' if node_id in upstream else 'downstream')
    at_risk = [x for x in exposed if x not in observed]
    blast = (f'{len(upstream)} upstream of {comp}, {len(exposed)} downstream of {origin}. '
             f'{len(observed & related)} show abnormal evidence. {len(at_risk)} potentially affected.')
    s['dependencies'] = {
        'nodes': [v for k,v in nodes.items() if k in related],
        'edges': [e for e in edges if e['source'] in related and e['target'] in related],
        'upstream': upstream, 'downstream': downstream, 'origin': origin,
        'exposed': exposed, 'at_risk': at_risk, 'blast_radius': blast,
    }
    _trace(
        s,
        'dependency',
        'trace_dependencies',
        f'Dependency blast radius: {blast}.',
        refs,
        tool_or_source='dependency_mapper',
        operation='map_blast_radius',
    )
    return s


def _next_adaptive_tools(s: State) -> list[str]:
    if s['loops'] > 1:
        return []
    if s['scenario'].get('platform'):
        if s['detection']['outcome'] == 'false_alarm':
            return []
        if s['detection']['classification'] in ('sql_transformation', 'application_code', 'schema_contract'):
            return ['inspect_configs_and_code', 'inspect_execution_history']
        return ['inspect_execution_history', 'inspect_configs_and_code']
    artifact_types = {
        item.get('type', '')
        for item in s['scenario'].get('evidence', [])
        if item.get('stage') == 'artifacts'
    }
    retrieved_artifacts = any(e.get('stage') == 'artifacts' for e in s['evidence'])
    if retrieved_artifacts or not artifact_types:
        return []
    next_tools: list[str] = []
    for tool_name in ('inspect_execution_history', 'inspect_dependencies', 'inspect_configs_and_code'):
        if artifact_types & READ_ONLY_TOOL_GROUPS[tool_name]:
            next_tools.append(tool_name)
    if not next_tools:
        next_tools.append('inspect_configs_and_code')
    if s['detection']['classification'] == 'unknown' or s['detection']['outcome'] == 'uncertain':
        next_tools.sort(key=lambda t: t != 'inspect_dependencies')
    elif s['detection']['classification'] in ('sql_transformation', 'application_code', 'schema_contract'):
        next_tools.sort(key=lambda t: t != 'inspect_configs_and_code')
    return next_tools


def evaluate(s: State) -> State:
    s['loops'] = s.get('loops', 0) + 1
    next_tools = _next_adaptive_tools(s)
    will_loop = (
        s['loops'] < MAX_INVESTIGATION_LOOPS
        and s['calls'] < MAX_TOOL_CALLS
        and time.monotonic() - s['started_monotonic'] < MAX_INVESTIGATION_SECONDS
        and bool(next_tools)
    )
    if will_loop:
        s['planned_tools'] = next_tools
        reason = f'Hypotheses require deeper artifact verification; queuing adaptive tools: {", ".join(next_tools)}.'
    else:
        reason = 'Sufficient evidence evaluated or investigation budget reached; proceeding to root-cause diagnosis.'
    _trace(
        s,
        'decision',
        'evaluate_hypotheses',
        f"Loop {s['loops']} evaluated {len(s['hypotheses'])} hypotheses. {reason}",
        tool_or_source='hypothesis_evaluator',
        operation='evaluate_and_route',
        hypotheses_updated=[f"{h['hypothesis_id']}:{h['status']}" for h in s['hypotheses']],
        metadata={
            'loops': s['loops'],
            'tool_calls': s['calls'],
            'next_tools': next_tools,
            'evaluations': [{k:h[k] for k in ('hypothesis_id','statement','status','supporting_evidence_ids','contradicting_evidence_ids')} for h in s['hypotheses']],
            'elapsed_seconds': round(time.monotonic() - s['started_monotonic'], 3),
        },
    )
    return s


def router(s: State) -> str:
    next_tools = _next_adaptive_tools(s)
    if (
        s.get('loops', 0) < MAX_INVESTIGATION_LOOPS
        and s.get('calls', 0) < MAX_TOOL_CALLS
        and time.monotonic() - s.get('started_monotonic', 0) < MAX_INVESTIGATION_SECONDS
        and bool(next_tools)
    ):
        return 'collect_evidence'
    return 'diagnose_root_cause'


def validate_evidence_references(claims: dict[str, Any], evidence: list[dict[str, Any]]) -> None:
    valid = {e['evidence_id'] for e in evidence}
    for key in ('supporting_evidence_ids', 'contradicting_evidence_ids'):
        refs = set(claims.get(key, []))
        if not refs.issubset(valid):
            raise ValueError(f'Unknown evidence reference(s) in {key}: {sorted(refs - valid)}')


def diagnose(s: State) -> State:
    prev_conf = s.get('current_confidence', 0)
    diag = build_diagnosis_payload(
        s['signal'],
        s['detection'],
        scoped(s),
        s['hypotheses'],
        s['dependencies'],

    )
    provider = _provider.get()
    diag['missing_information'].extend(s.get('errors', []))
    if any(t['event_type'] == 'budget_exhausted' for t in s['trace']) or _next_adaptive_tools(s):
        diag['missing_information'].append('Retrieval budget prevented complete verification.')
        diag['confidence_score'] = min(44, diag['confidence_score'])
        diag['confidence_band'] = 'low'
    if s['input_injection_detected']:
        diag['missing_information'].append('Suspicious input detected. Verify original records with an authorized source.')
    s['ai_analysis'] = {}
    if provider.name != 'mock' and s['evidence'] and not s['input_injection_detected']:
        try:
            ai_notes = provider.analyze_incident(signal_summary(s['signal']), scoped(s), s['detection'], s['dependencies'])
            if not ai_notes or not ai_notes.get('supporting_evidence_ids'):
                _trace(s, 'provider_error', 'analyze_error_with_llm', 'No usable cited model response. Local findings retained.',
                       metadata={'errors': provider.provider_errors})
            else:
                perspectives = ai_notes.get('model_perspectives') or [ai_notes]
                for item in perspectives:
                    validate_evidence_references(item, scoped(s))
                s['ai_analysis'] = ai_notes
                refs = ai_notes['supporting_evidence_ids']
                if (ai_notes.get('root_cause_explanation') and s['detection']['outcome'] == 'incident'
                        and set(refs) <= set(diag['supporting_evidence_ids'])):
                    diag['causal_chain'].append(
                        f"Advisory interpretation ({ai_notes.get('provider', provider.name)}) [{', '.join(refs)}] {ai_notes['root_cause_explanation']}")
                seen = set()
                for item in perspectives:
                    source = item.get('provider', provider.name)
                    for statement in item.get('additional_hypotheses', []):
                        if statement in seen or len(seen) >= 4:
                            continue
                        seen.add(statement)
                        hypothesis = {
                            'hypothesis_id': f'hyp-ai-{len(seen)}',
                            'statement': statement,
                            'status': 'unresolved',
                            'rationale': f'Post-evidence suggestion from {source}. Requires independent verification.',
                            'supporting_evidence_ids': item['supporting_evidence_ids'],
                        }
                        s['hypotheses'].append({
                            **hypothesis,
                            'failure_domain': 'unknown',
                            'contradicting_evidence_ids': [],
                            'confidence_impact': 'Advisory insight (unweighted)',
                        })
                        diag['alternative_hypotheses'].append(hypothesis)
                _trace(
                    s,
                    'ai_analysis',
                    'analyze_error_with_llm',
                    ai_notes.get('root_cause_explanation') or f'Completed structured error analysis via {provider.name}.',
                    ai_notes.get('supporting_evidence_ids', []),
                    tool_or_source=f'{provider.name} ({provider.model_id})',
                    operation='post_evidence_error_analysis',
                    metadata={
                        'provider_runs': getattr(provider, 'provider_runs', []),
                        'provider_errors': getattr(provider, 'provider_errors', []),
                    },
                )
        except Exception as exc:
            provider.provider_errors.append(f'Analysis unavailable or rejected ({type(exc).__name__})')
            _trace(
                s,
                'provider_error',
                'analyze_error_with_llm',
                f'{provider.name} post-evidence error analysis failed; deterministic diagnosis retained: {type(exc).__name__}',
                tool_or_source=provider.name,
                operation='post_evidence_error_analysis',
            )

    validate_evidence_references(diag, s['evidence'])
    s['diagnosis'] = diag
    s['current_confidence'] = diag['confidence_score']
    _trace(
        s,
        'diagnosis',
        'diagnose_root_cause',
        diag['root_cause'],
        diag['supporting_evidence_ids'],
        tool_or_source='diagnostic_synthesizer',
        operation='diagnose_and_calibrate',
        confidence_before=prev_conf,
        confidence_after=diag['confidence_score'],
        missing_evidence=diag['missing_information'],
        metadata={'confidence_score': diag['confidence_score'], 'confidence_band': diag['confidence_band']},
    )
    return s


def recommend(s: State) -> State:
    assert_no_execution_allowed('review')
    diag_model = Diagnosis.model_validate(s['diagnosis'])
    rem = build_remediation_recommendation(s['signal'], s['detection'], s['diagnosis'], scoped(s))
    ai_notes = s.get('ai_analysis') or {}
    if (s['detection']['outcome'] == 'incident' and ai_notes.get('recommended_action')
            and set(ai_notes['supporting_evidence_ids']) <= set(diag_model.supporting_evidence_ids)
            and not diag_model.contradicting_evidence_ids):
        rem.alternative_options.append(f"Model suggestion [{', '.join(ai_notes['supporting_evidence_ids'])}] {ai_notes['recommended_action']}")
    s['remediation'] = rem.model_dump(mode='json')
    _trace(
        s,
        'recommendation',
        'recommend_remediation',
        f'Generated unexecuted remediation recommendation: {rem.action}',
        diag_model.supporting_evidence_ids,
        tool_or_source='remediation_planner',
        operation='draft_proposal_readonly',
        metadata={'recommendation_id': rem.recommendation_id, 'execution_allowed': False},
    )
    return s


def assess_risk_node(s: State) -> State:
    rem = RemediationRecommendation.model_validate(s['remediation'])
    risk = build_risk_assessment(s['detection'], s['diagnosis'], rem, s['dependencies'], s.get('bundle', {}))
    ai_notes = s.get('ai_analysis') or {}
    if ai_notes.get('risk_notes'):
        risk.operational_impact.append(f"AI risk note [{', '.join(ai_notes['supporting_evidence_ids'])}] {ai_notes['risk_notes']}")
    s['risk_assessment'] = risk.model_dump(mode='json')
    _trace(
        s,
        'risk_assessment',
        'assess_risk',
        f'Risk assessed as {risk.risk_level}; probability: {risk.probability}.',
        tool_or_source='risk_assessor',
        operation='compute_risk_and_impact',
        missing_evidence=risk.unavailable_information,
        metadata={'risk_level': risk.risk_level},
    )
    return s


def plan_validation_rollback_node(s: State) -> State:
    rem = RemediationRecommendation.model_validate(s['remediation'])
    val, rb = build_validation_and_rollback(s['detection'], rem, scoped(s))
    ai_notes = s.get('ai_analysis') or {}
    checks = set()
    for item in ai_notes.get('model_perspectives') or [ai_notes]:
        for chk in item.get('validation_checks', []):
            if chk not in checks and len(checks) < 4:
                checks.add(chk)
                val.post_remediation_verification_steps.append(f"[{', '.join(item['supporting_evidence_ids'])}] {chk}")
    s['validation_plan'] = val.model_dump(mode='json')
    s['rollback_plan'] = rb.model_dump(mode='json')
    _trace(
        s,
        'planning',
        'plan_validation_rollback',
        f'Generated {len(val.pre_remediation_checks) + len(val.post_remediation_verification_steps)} proposed validation check(s) and {len(rb.rollback_steps)} rollback step(s); none executed.',
        tool_or_source='validation_rollback_planner',
        operation='draft_verification_and_rollback',
    )
    return s


def build_approval_package_node(s: State) -> State:
    assert_no_execution_allowed('review')
    pkg = assemble_approval_package(
        incident_id=s['incident_id'],
        detection=s['detection'],
        initial_signal={
            **signal_summary(s['signal']),
            **{key: s['bundle'][key] for key in ('environment', 'business_context', 'alerts')
               if s['bundle'].get(key)},
        },
        diagnosis=Diagnosis.model_validate(s['diagnosis']),
        evidence=s['evidence'],
        hypotheses=s['hypotheses'],
        dependencies=s['dependencies'],
        trace=s['trace'],
        remediation=RemediationRecommendation.model_validate(s['remediation']),
        risk=RiskAssessment.model_validate(s['risk_assessment']),
        validation=ValidationDetails.model_validate(s['validation_plan']),
        rollback=RollbackDetails.model_validate(s['rollback_plan']),
        approval=ApprovalDecisionRecord(status='PENDING'),
    )
    s['approval_package'] = pkg.model_dump(mode='json')
    _trace(
        s,
        'approval_gate',
        'generate_approval_package',
        'Validated Level 2 JSON & human-readable approval package ready at Human Approval Gate. Execution status: NOT_EXECUTED.',
        tool_or_source='approval_package_builder',
        operation='assemble_and_validate_package',
        metadata={'execution_status': 'NOT_EXECUTED', 'approval_status': 'PENDING'},
    )
    return s


def build_graph():
    g = StateGraph(State)
    nodes = [
        ('ingest_signal', ingest),
        ('detect_anomaly', detect),
        ('generate_hypotheses', hypotheses_node),
        ('plan_investigation', plan),
        ('collect_evidence', collect),
        ('correlate_evidence', correlate),
        ('trace_dependencies', impact),
        ('evaluate_hypotheses', evaluate),
        ('diagnose_root_cause', diagnose),
        ('recommend_remediation', recommend),
        ('assess_risk', assess_risk_node),
        ('plan_validation_rollback', plan_validation_rollback_node),
        ('generate_approval_package', build_approval_package_node),
    ]
    for n, f in nodes:
        g.add_node(n, f)

    g.add_edge(START, 'ingest_signal')
    g.add_edge('ingest_signal', 'detect_anomaly')
    g.add_edge('detect_anomaly', 'generate_hypotheses')
    g.add_edge('generate_hypotheses', 'plan_investigation')
    g.add_edge('plan_investigation', 'collect_evidence')
    g.add_edge('collect_evidence', 'correlate_evidence')
    g.add_edge('correlate_evidence', 'trace_dependencies')
    g.add_edge('trace_dependencies', 'evaluate_hypotheses')
    g.add_conditional_edges(
        'evaluate_hypotheses',
        router,
        {'collect_evidence': 'collect_evidence', 'diagnose_root_cause': 'diagnose_root_cause'},
    )
    g.add_edge('diagnose_root_cause', 'recommend_remediation')
    g.add_edge('recommend_remediation', 'assess_risk')
    g.add_edge('assess_risk', 'plan_validation_rollback')
    g.add_edge('plan_validation_rollback', 'generate_approval_package')
    g.add_edge('generate_approval_package', END)
    return g.compile()


GRAPH = build_graph()


def run_investigation(
    signal: Union[dict, Signal],
    scenario_id: Optional[str] = None,
    bundle: Optional[Union[dict, IncidentBundle]] = None,
    target_url: Optional[str] = None,
    raw_logs: Optional[str] = None,
    investigation_notes: Optional[str] = None,
    follow_up_of: Optional[str] = None,
    platform: bool = False,
    simulated: bool = False,
) -> InvestigationResult:
    assert_no_execution_allowed('investigate')
    t0, cpu0 = time.monotonic(), time.process_time()
    if isinstance(signal, Signal):
        signal = signal.model_dump(mode='json')
    if isinstance(bundle, IncidentBundle):
        bundle = bundle.model_dump(mode='json')

    if bundle is not None:
        bundle = IncidentBundle.model_validate(bundle).model_dump(mode='json')
        validate_document('incident-bundle', bundle)
    if platform and (bundle or scenario_id or target_url or raw_logs):
        raise ValueError('Platform lookup accepts a signal only')
    # Untrusted evidence cannot direct network requests.
    resolved_url = target_url
    if resolved_url:
        validate_public_http_url(str(resolved_url))

    if platform:
        if not signal.get('component') or signal['component'] == 'unknown':
            raise ValueError('Platform lookup needs a component')
        sc = {'platform': True, 'evidence': []}
        data_mode = 'demo'
        bundle = {}
    elif scenario_id:
        sc = get_agent_bundle_for_scenario(scenario_id)
        bundle = sc['bundle']
        signal = {
            **signal,
            'title': signal.get('title') or sc['title'],
            'component': sc['component'],
            'description': signal.get('description') or sc['description'],
            'observed_at': signal.get('observed_at') or sc['observed_at'],
        }
        data_mode = 'demo'
    elif bundle:
        clean_bundle = strip_answer_keys(bundle)
        records = bundle_to_evidence_records(clean_bundle)
        if resolved_url:
            from urllib.parse import urlparse
            host = urlparse(str(resolved_url)).hostname or 'website'
            clean_bundle.setdefault('component', host)
        sc = {
            'id': None,
            'simulated': simulated,
            'title': clean_bundle.get('title', 'Submitted incident bundle'),
            'component': clean_bundle.get('component') or clean_bundle.get('service') or 'unknown',
            'observed_at': clean_bundle.get('observed_at') or datetime.now(timezone.utc).isoformat(),
            'description': clean_bundle.get('description') or clean_bundle.get('title', ''),
            'bundle': clean_bundle,
            'evidence': records,
            'target_url': resolved_url,
        }
        signal = {
            **signal,
            'incident_id': signal.get('incident_id') or clean_bundle.get('incident_id'),
            'title': clean_bundle.get('title', signal.get('title', 'Submitted incident bundle')),
            'component': sc['component'],
            'description': sc['description'],
            'observed_at': sc['observed_at'],
            'context': {**(signal.get('context') or {}), **({'target_url': resolved_url} if resolved_url else {})},
        }
        data_mode = 'demo' if simulated else 'submitted'
    else:
        # Support Level 1 Signal with optional inline context.logs/metrics/events, raw_logs, or target_url
        clean_sig = strip_answer_keys(signal)
        ctx = clean_sig.get('context') or {}
        now_iso = clean_sig.get('observed_at') or datetime.now(timezone.utc).isoformat()
        parsed_raw_logs = []
        if raw_logs and raw_logs.strip():
            for line in raw_logs.splitlines():
                txt = line.strip()
                if txt and len(parsed_raw_logs) < 30:
                    parsed_raw_logs.append({
                        'source': 'pasted_logs',
                        'type': 'application_log',
                        'resource': clean_sig.get('component') or 'unknown',
                        'timestamp': now_iso,
                        'excerpt': txt[:1000],
                    })
        comp = clean_sig.get('component') or ''
        if (not comp or comp == 'unknown') and resolved_url:
            from urllib.parse import urlparse
            comp = urlparse(str(resolved_url)).hostname or 'website'
        comp = comp or 'unknown'
        inline_bundle = {
            'title': clean_sig.get('title') or (f'Live check on {comp}' if resolved_url else 'Live signal'),
            'component': comp,
            'observed_at': now_iso,
            'description': clean_sig.get('description') or (f'Read-only live inspection of {resolved_url}' if resolved_url else ''),
            'alerts': ctx.get('alerts', []),
            'metrics': ctx.get('metrics', []),
            'logs': list(ctx.get('logs', [])) + parsed_raw_logs,
            'events': ctx.get('events', []),
            'dependencies': ctx.get('dependencies', []),
            'artifacts': ctx.get('artifacts', []),
            'business_context': ctx.get('business_context', {}),
        }
        if clean_sig.get('metric') and not inline_bundle['metrics']:
            inline_bundle['metrics'].append({
                'name': clean_sig['metric'],
                'resource': comp,
                'value': clean_sig.get('value'),
                'baseline': clean_sig.get('baseline'),
                'timestamp': inline_bundle['observed_at'],
            })
        inline_bundle = IncidentBundle.model_validate(inline_bundle).model_dump(mode='json')
        validate_document('incident-bundle', inline_bundle)
        records = bundle_to_evidence_records(inline_bundle)
        sc = {'id': None, 'title': inline_bundle['title'], 'evidence': records, 'target_url': resolved_url}
        signal = {
            **clean_sig,
            'title': inline_bundle['title'],
            'component': comp,
            'description': inline_bundle['description'],
            'observed_at': now_iso,
            'context': {**ctx, **({'target_url': resolved_url} if resolved_url else {})},
        }
        bundle = inline_bundle
        data_mode = 'live'

    if investigation_notes:
        signal['investigation_notes'] = str(redact(investigation_notes))[:500]

    provider = copy.deepcopy(get_provider())
    provider.reset_counters()
    for client in getattr(provider, 'providers', [provider]):
        client.deadline = t0 + MAX_INVESTIGATION_SECONDS
    token = _provider.set(provider)
    try:
        result = GRAPH.invoke({'signal': signal, 'scenario': sc, 'bundle': bundle or {}, 'started_monotonic': t0})
    finally:
        _provider.reset(token)
    result['trace'].append(
        TraceEvent(
            event_type='decision',
            step='provider_selection',
            summary=f'Configured provider: {provider.name}; deterministic local inference remains available.',
            tool_or_source=provider.name,
            operation='record_provider_usage',
            metadata={'provider': provider.name, 'model': getattr(provider, 'model_id', 'deterministic-local-v2')},
        ).model_dump(mode='json')
    )

    final = InvestigationResult(
        incident_id=result['incident_id'],
        data_mode=data_mode,
        bundle_checksum=result.get('bundle_checksum'),
        deduplication=result.get('deduplication', {}),
        detection=result['detection'],
        investigation={
            'hypotheses': result['hypotheses'],
            'evidence': result['evidence'],
            'timeline': result['trace'],
            'dependency_map': result['dependencies'],
            'domain_scores': result.get('domain_scores', {}),
            'tool_calls': result['calls'],
            'source_errors': result['errors'],
        },
        diagnosis=Diagnosis.model_validate(result['diagnosis']),
        remediation=RemediationRecommendation.model_validate(result['remediation']),
        risk_assessment=RiskAssessment.model_validate(result['risk_assessment']),
        validation_plan=ValidationDetails.model_validate(result['validation_plan']),
        rollback_plan=RollbackDetails.model_validate(result['rollback_plan']),
        approval_package=result['approval_package'],
        approval=ApprovalDecisionRecord(status='PENDING'),
        execution_status='NOT_EXECUTED',
        follow_up_of=follow_up_of,
        safety={
            'read_only': True,
            'secret_redaction_applied': True,
            'prompt_injection_detected': result.get('input_injection_detected', False)
            or any(e['prompt_injection_detected'] for e in result['evidence']),
            'changes_applied': False,
            'execution_status': 'NOT_EXECUTED',
        },
        usage={
            'provider': provider.name,
            'model': getattr(provider, 'model_id', 'deterministic-local-v2'),
            'temperature': getattr(provider, 'temperature', 0.0),
            'seed': getattr(provider, 'seed', None),
            'prompt_versions': getattr(provider, 'prompt_versions', {}),
            'model_invocations': getattr(provider, 'model_invocations', 0),
            'prompt_tokens': getattr(provider, 'prompt_tokens_estimate', 0),
            'completion_tokens': getattr(provider, 'completion_tokens_estimate', 0),
            'token_count_method': getattr(provider, 'token_count_method', 'none') if provider.name != 'mock' else 'none',
            'provider_runs': getattr(provider, 'provider_runs', []),
            'model_perspectives': (result.get('ai_analysis') or {}).get('model_perspectives', []),
            'tool_call_count': result['calls'],
            'duration_seconds': round(time.monotonic() - t0, 5),
            'process_cpu_seconds': round(time.process_time() - cpu0, 5),
            'process_peak_rss_mib': peak_rss(),
            'external_api_requests': provider.api_requests + sum(t.get('tool_or_source') == 'probe_live_endpoint' and t['event_type'] == 'tool_call' for t in result['trace']),
            'model_attempts': provider.attempts,
            'provider_errors': provider.provider_errors,
            'source_mode': 'platform' if platform else 'scenario' if scenario_id else 'probe' if target_url else 'submitted',
        },
        trace=[TraceEvent.model_validate(t) for t in result['trace']],
    )

    package = final.approval_package
    package.investigation_trace = result['trace']
    package.usage = final.usage
    package.safety = final.safety
    package.follow_up_of = follow_up_of
    validate_approval_package_schema(package.model_dump(mode='json'))
    return final


def peak_rss():
    try:
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(rss / (1024 ** 2 if sys.platform == 'darwin' else 1024), 2)
    except ImportError:
        return None
