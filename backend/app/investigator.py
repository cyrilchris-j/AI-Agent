"""Autonomous read-only investigation, diagnosis, remediation planning, risk, validation, and rollback engine."""
from datetime import datetime, timezone
import difflib
import json
import re
from typing import Any, Optional
from uuid import uuid4
from .models import (
    ApprovalDecisionRecord,
    ApprovalPackage,
    Diagnosis,
    ProposedChange,
    RemediationRecommendation,
    RiskAssessment,
    RollbackDetails,
    ValidationDetails,
)
from .safety import validate_approval_package_schema

HEALTHY_TERMS = (
    'remained normal',
    'no downstream error',
    'health checks remained',
    'returned to baseline',
    'no degradation',
    'within baseline',
    '200 ok',
    'zero errors',
)

ERROR_TERMS = (
    'failed',
    'failure',
    'timeout',
    'denied',
    'aborted',
    'unauthorized',
    'invalid',
    'too many requests',
    'refused',
    '404',
    '504',
    'timed out',
    'error',
    'exception',
    'oomkilled',
    'exit code 137',
    '403',
    '401',
    '429',
    '503',
    '502',
    '500',
    'rejected',
    'exhausted',
    'exceeded',
    'mismatch',
    'not grouped',
    'permissiondenied',
    'crashloop',
    'halted',
    'stopped',
    'fell to 0',
)

DOMAIN_RULES: dict[str, dict[str, Any]] = {
    'data_pipeline': {
        'label': 'Data pipeline failure',
        'source_types': {'pipeline_run': 3.0, 'execution_history': 2.0},
        'keywords': [
            ('extract stage', 3.0),
            ('pipeline', 2.0),
            ('throughput fell to 0', 3.0),
            ('rows_ingested', 2.5),
            ('queue depth', 2.0),
            ('retry count', 2.0),
            ('read timeout', 2.0),
            ('run status: failed', 3.0),
            ('ingest', 1.5),
        ],
    },
    'schema_contract': {
        'label': 'Schema or data-contract mismatch',
        'source_types': {'schema_snapshot': 3.5},
        'keywords': [
            ('schema', 2.5),
            ('contract', 2.5),
            ('type mismatch', 3.5),
            ('expects integer', 3.0),
            ('expects string', 2.5),
            ('nullable field', 2.5),
            ('compatibility check', 3.0),
            ('dlq', 1.5),
            ('dead-letter', 1.5),
        ],
    },
    'sql_transformation': {
        'label': 'SQL or transformation error',
        'source_types': {'query_log': 3.5, 'sql_artifact': 3.5},
        'keywords': [
            ('compilation error', 3.5),
            ('group by', 3.5),
            ('not grouped or aggregated', 4.0),
            ('sql', 2.5),
            ('transform', 2.0),
            ('materialization', 2.5),
            ('select ', 1.5),
        ],
    },
    'gcp_service': {
        'label': 'Cloud service availability degradation',
        'source_types': {'cloud_log': 2.5},
        'keywords': [
            ('storage-service', 3.0),
            ('503', 3.0),
            ('service unavailable', 3.0),
            ('availability dropped', 2.5),
            ('pool exhausted', 2.5),
            ('connection pool', 2.5),
            ('cloud', 1.5),
            ('gcp', 2.0),
        ],
    },
    'service_degradation': {
        'label': 'Service degradation or misconfiguration',
        'source_types': {'service_map': 1.0, 'http_probe': 1.5},
        'keywords': [
            ('503', 2.5),
            ('502', 2.5),
            ('504', 2.5),
            ('status 500', 2.5),
            ('status 502', 3.0),
            ('status 503', 3.0),
            ('status 504', 3.0),
            ('service unavailable', 2.5),
            ('latency degraded', 2.5),
            ('elevated response latency', 2.5),
            ('slo', 2.0),
            ('connection pool', 2.0),
            ('saturated', 2.0),
        ],
    },
    'auth_connectivity': {
        'label': 'Authentication or permission failure',
        'source_types': {},
        'keywords': [
            ('403', 3.5),
            ('401', 3.5),
            ('permissiondenied', 3.5),
            ('unauthorized', 3.0),
            ('forbidden', 3.0),
            ('workload identity', 3.5),
            ('iam', 3.0),
            ('roles/', 3.0),
            ('lacks', 2.0),
            ('read role', 2.5),
        ],
    },
    'infrastructure_config': {
        'label': 'Infrastructure or runtime configuration change',
        'source_types': {},
        'keywords': [
            ('oomkilled', 4.0),
            ('exit code 137', 4.0),
            ('memory limit', 3.5),
            ('memory pressure', 3.0),
            ('helm', 3.0),
            ('crashloopbackoff', 3.0),
            ('runtime configuration', 2.5),
            ('pod', 2.0),
            ('memory:', 1.5),
            ('exit_code', 3.0),
            ('working set', 2.0),
            ('dns resolution failed', 3.5),
            ('sslerror', 3.5),
            ('connecterror', 3.0),
            ('readtimeout', 3.0),
        ],
    },
    'api_dependency': {
        'label': 'API failure or rate limiting',
        'source_types': {},
        'keywords': [
            ('429', 4.0),
            ('too many requests', 4.0),
            ('rate limit', 3.5),
            ('retry-after', 3.5),
            ('throttl', 3.0),
            ('upstream api', 2.5),
            ('upstream-api', 2.5),
        ],
    },
    'data_quality': {
        'label': 'Data-quality violation',
        'source_types': {'quality_report': 3.5, 'source_snapshot': 2.5},
        'keywords': [
            ('null rate', 4.0),
            ('quality gate', 3.5),
            ('quality check', 3.5),
            ('expect_column', 3.5),
            ('not_null', 3.0),
            ('incomplete records', 3.0),
            ('quality threshold', 3.0),
            ('contain null', 3.0),
        ],
    },
    'application_code': {
        'label': 'Application-code defect',
        'source_types': {'code_snippet': 3.5},
        'keywords': [
            ('typeerror', 4.0),
            ('valueerror', 3.5),
            ('keyerror', 3.5),
            ('unhandled exception', 3.5),
            ('type conversion', 3.0),
            ('nonetype', 3.5),
            ('src/handlers', 2.5),
            ('code revision', 2.5),
            ('status 404', 3.0),
            ('http 404', 3.0),
        ],
    },
}

SOURCE_RELIABILITY = {
    'metric': 0.75,
    'log': 0.72,
    'application_log': 0.72,
    'cloud_log': 0.78,
    'http_probe': 0.84,
    'network_preflight': 0.82,
    'pipeline_run': 0.82,
    'pipeline_log': 0.76,
    'schema_snapshot': 0.84,
    'query_log': 0.82,
    'sql_artifact': 0.84,
    'code_snippet': 0.84,
    'configuration_snapshot': 0.82,
    'git_history': 0.78,
    'change_history': 0.78,
    'execution_history': 0.76,
    'service_map': 0.80,
    'service_dependency': 0.80,
    'quality_report': 0.82,
    'source_snapshot': 0.76,
    'health_check': 0.78,
    'health': 0.78,
}


def excerpt_text(item: dict[str, Any]) -> str:
    ex = item.get('excerpt', '')
    if isinstance(ex, dict):
        if ex.get('summary'):
            return str(ex['summary'])
        parts = [f'{k}={v}' for k, v in ex.items() if v not in (None, '', [])]
        return '; '.join(parts)
    return str(ex)


def is_healthy_record(item: dict[str, Any]) -> bool:
    txt = excerpt_text(item).lower()
    return any(term in txt for term in HEALTHY_TERMS)


def is_error_record(item: dict[str, Any]) -> bool:
    if item.get('source_type') in ('service_map', 'service_dependency', 'quarantined', 'configuration_snapshot',
                                    'schema_snapshot', 'sql_artifact', 'code_snippet', 'git_history', 'change_history'):
        return False
    txt = excerpt_text(item).lower()
    ex = item.get('excerpt')
    if isinstance(ex, dict) and item.get('source_type') == 'http_probe':
        sc = ex.get('status_code')
        if ex.get('error') or (isinstance(sc, int) and sc >= 400):
            return True
        if isinstance(ex.get('latency_ms'), (int, float)) and float(ex['latency_ms']) >= 2500:
            return True
        return False
    if is_healthy_record(item) and not any(k in txt for k in ('error rate', 'timeout', 'failed', '403', '429', '503', '500', 'oom')):
        return False
    if isinstance(ex, dict) and isinstance(ex.get('value'), (int, float)) and isinstance(ex.get('baseline'), (int, float)):
        val, base = float(ex['value']), float(ex['baseline'])
        if base > 0 and (val / base >= 1.5 or val <= base * 0.25):
            return True
        return base == 0 and val > 0
    if re.search(r'\b(?:no|zero|0) (?:errors?|failures?)\b', txt):
        return False
    return any((not term.isnumeric() and term in txt) or (term.isnumeric() and
                re.search(r'(?<![\d.])' + term + r'(?![\d.])', txt)) for term in ERROR_TERMS)


def deduplicate_alerts(signal: dict[str, Any], bundle: dict[str, Any]) -> dict[str, Any]:
    alerts = list(bundle.get('alerts') or [])
    primary_comp = str(signal.get('component') or 'unknown')
    if not alerts:
        has_sig = bool(signal.get('title'))
        return {
            'total_alerts': 1 if has_sig else 0,
            'unique_alerts': 1 if has_sig else 0,
            'duplicate_count': 0,
            'duplicate_fingerprints': [],
            'correlated_groups': [[primary_comp]] if has_sig else [],
            'independent_components': [],
            'correlation_classification': 'single_signal' if has_sig else 'none',
            'correlation_summary': (
                f'Single abnormal signal on {primary_comp}; no duplicate alert storm.'
                if has_sig
                else 'No alert objects supplied.'
            ),
        }

    # Build undirected component adjacency from dependency metadata
    adj: dict[str, set[str]] = {primary_comp: set()}
    for dep in list(bundle.get('dependencies') or []):
        if isinstance(dep, dict):
            src = str(dep.get('source') or dep.get('resource') or primary_comp)
            tgt = str(dep.get('target') or primary_comp)
            adj.setdefault(src, set()).add(tgt)
            adj.setdefault(tgt, set()).add(src)

    seen: dict[str, int] = {}
    unique_items: list[dict[str, Any]] = []
    alert_components: set[str] = set()
    for al in alerts:
        comp = str(al.get('component') or al.get('resource') or primary_comp)
        name = str(al.get('name') or al.get('metric') or 'alert')
        fp = al.get('fingerprint') or f'{comp}:{name}'
        seen[fp] = seen.get(fp, 0) + 1
        alert_components.add(comp)
        if seen[fp] == 1:
            unique_items.append({'fingerprint': fp, 'component': comp, 'metric': name})

    # Find connected component groups across alerted components
    unvisited = set(alert_components)
    correlated_groups: list[list[str]] = []
    while unvisited:
        start = sorted(unvisited)[0]
        queue = [start]
        comp_group: set[str] = set()
        while queue:
            cur = queue.pop(0)
            if cur in comp_group:
                continue
            comp_group.add(cur)
            for nb in adj.get(cur, ()):
                if nb not in comp_group:
                    queue.append(nb)
        alert_group = sorted(c for c in comp_group if c in alert_components)
        correlated_groups.append(alert_group)
        unvisited -= set(alert_group)

    dups = [fp for fp, cnt in seen.items() if cnt > 1]
    unique_count = len(seen)
    if len(alerts) > unique_count and len(correlated_groups) <= 1 and unique_count == 1:
        classification = 'duplicate_alert_storm'
        summary = f'{len(alerts) - unique_count} duplicate alert(s) collapsed into 1 unique alert on {", ".join(sorted(alert_components))}.'
    elif len(correlated_groups) > 1:
        classification = 'independent_failures_detected'
        summary = (
            f'Detected {len(correlated_groups)} disconnected component group(s) across alerts: '
            + '; '.join(', '.join(g) for g in correlated_groups)
        )
    elif unique_count > 1:
        classification = 'correlated_multi_symptom'
        summary = (
            f'Collapsed {len(alerts)} alert(s) into {unique_count} distinct symptom(s) '
            f'along connected dependency group {", ".join(correlated_groups[0])}.'
        )
    else:
        classification = 'single_signal'
        summary = f'Single unique alert on {", ".join(sorted(alert_components))}.'

    return {
        'total_alerts': len(alerts),
        'unique_alerts': unique_count,
        'duplicate_count': max(0, len(alerts) - unique_count),
        'duplicate_fingerprints': dups,
        'correlated_groups': correlated_groups,
        'independent_components': [g[0] for g in correlated_groups[1:]] if len(correlated_groups) > 1 else [],
        'correlation_classification': classification,
        'correlation_summary': summary,
    }


def score_domains(evidence: list[dict[str, Any]], signal: dict[str, Any]) -> dict[str, float]:
    scores = {d: 0.0 for d in DOMAIN_RULES}
    signal_blob = f"{signal.get('title', '')} {signal.get('description', '')}".lower()

    for domain, rule in DOMAIN_RULES.items():
        for kw, weight in rule['keywords']:
            if kw in signal_blob:
                scores[domain] += weight * 0.5

    for ev in evidence:
        if ev['source_type'] in ('service_map', 'service_dependency', 'quarantined') or is_healthy_record(ev):
            continue
        txt = f"{ev.get('source_name', '')} {ev.get('resource_ref', '')} {excerpt_text(ev)}".lower()
        stype = ev.get('source_type', '')
        for domain, rule in DOMAIN_RULES.items():
            scores[domain] += rule['source_types'].get(stype, 0.0)
            for kw, weight in rule['keywords']:
                if kw in txt:
                    scores[domain] += weight

    # Disambiguate gcp_service vs generic service_degradation when cloud cues are present
    if not any(e['source_type'] == 'cloud_log' or any(x in excerpt_text(e).lower() for x in ('gcp', 'google cloud', 'bigquery')) for e in evidence):
        scores['gcp_service'] = 0
    if scores['gcp_service'] > 0 and scores['service_degradation'] > 0:
        if scores['gcp_service'] >= scores['service_degradation']:
            scores['service_degradation'] *= 0.6
    return {k: round(v, 2) for k, v in scores.items()}


def assess_triage(
    evidence: list[dict[str, Any]],
    signal: dict[str, Any],
    bundle: dict[str, Any],
    domain_scores: dict[str, float],
) -> dict[str, Any]:
    error_evs = [e for e in evidence if is_error_record(e)]
    healthy_evs = [e for e in evidence if is_healthy_record(e)]
    all_text = ' '.join(excerpt_text(e).lower() for e in evidence) + ' ' + str(signal.get('description', '')).lower()
    comp = signal.get('component', 'unknown')

    best_domain = max(domain_scores, key=lambda d: domain_scores[d]) if domain_scores else 'unknown'
    best_score = domain_scores.get(best_domain, 0.0)
    if best_score < 2.0:
        best_domain = 'unknown'

    # False alarm: healthy evidence + returned to baseline or clean 200 OK live probe + no sustained failures
    if healthy_evs and not error_evs and (
        'returned to baseline' in all_text
        or 'subsequent' in all_text
        or 'remained normal' in all_text
        or 'within baseline' in all_text
    ):
        return {
            'is_incident': False,
            'outcome': 'false_alarm',
            'classification': 'unknown',
            'severity': 'low',
            'first_affected_component': comp,
            'symptom': signal.get('description') or signal.get('title', ''),
            'business_impact': 'None observed; service health probes remained within baseline.',
            'sla_impact': 'No SLA breach corroborated.',
            'rationale': 'Observed spike recovered immediately to baseline or live endpoint health check returned within baseline.',
        }

    # Sparse / insufficient evidence: zero evidence or isolated single metric without log/run corroboration
    non_health_non_dep = [e for e in evidence if e.get('source_type') not in ('service_map', 'service_dependency')]
    corroborating_logs_or_runs = [
        e for e in error_evs
        if e.get('source_type') in ('application_log', 'cloud_log', 'pipeline_run', 'query_log', 'pipeline_log', 'quality_report', 'schema_snapshot', 'http_probe')
    ]
    if not error_evs or (not corroborating_logs_or_runs and len({(e.get('source_type'),excerpt_text(e)) for e in error_evs}) < 2):
        return {
            'is_incident': False,
            'outcome': 'uncertain',
            'classification': best_domain if best_score >= 3.0 else 'unknown',
            'severity': 'low',
            'first_affected_component': comp,
            'symptom': signal.get('description') or signal.get('title', ''),
            'business_impact': 'Unavailable — insufficient telemetry to verify operational impact.',
            'sla_impact': 'Unknown',
            'rationale': 'No direct failure or independent abnormal samples establish a sustained incident.',
        }

    # Genuine incident (or conflicting incident with real errors + healthy probes)
    severity = 'medium'
    critical_cues = ('100%' in all_text and ('403' in all_text or 'permissiondenied' in all_text)) or (
        bundle.get('environment') == 'production' and ('503' in all_text or '429' in all_text or '403' in all_text)
    )
    high_cues = any(
        k in all_text
        for k in (
            'fell to 0',
            'oomkilled',
            'exit code 137',
            'compilation error',
            '100%',
            'quality gate stopped',
            '503',
            '429',
            'unhandled',
            'typeerror',
            'retry count',
        )
    )
    if critical_cues:
        severity = 'critical'
    elif high_cues or len(error_evs) >= 2:
        severity = 'high'
    if healthy_evs and error_evs:
        # Conflicting evidence lowers confidence & keeps severity measured if not critical
        severity = 'medium' if severity == 'high' and len(error_evs) <= 2 else severity

    bctx = bundle.get('business_context') or {}
    biz_impact = bctx.get('impact_note') or 'Unavailable from technical telemetry — verify business SLA mapping.'
    sla_impact = bctx.get('sla_target') or 'Unknown'

    if severity == 'medium' and ('sla' in all_text and ('breach' in all_text or 'exceed' in all_text)):
        severity = 'high'
    rationale = (
        f'{severity.title()} severity based on {bundle.get("environment") or "unspecified environment"}, '
        f'production outage cues={bool(critical_cues)}, high-impact cues={bool(high_cues)}, '
        f'SLA context={sla_impact}. Corroborated {len(error_evs)} abnormal telemetry signal(s) across retrieved sources'
        + (f'; note {len(healthy_evs)} conflicting healthy observation(s).' if healthy_evs else '.')
    )

    return {
        'is_incident': True,
        'evidence_ids': [e['evidence_id'] for e in error_evs],
        'outcome': 'incident',
        'classification': best_domain,
        'severity': severity,
        'first_affected_component': comp,
        'symptom': signal.get('description') or signal.get('title', ''),
        'business_impact': biz_impact,
        'sla_impact': sla_impact,
        'rationale': rationale,
    }


def build_candidate_hypotheses(
    signal: dict[str, Any],
    domain_scores: dict[str, float],
    model_proposals: list[str],
) -> list[dict[str, Any]]:
    ranked = sorted(domain_scores.items(), key=lambda kv: kv[1], reverse=True)
    top_domains = [d for d, sc in ranked if sc > 0][:3]
    if not top_domains:
        top_domains = ['infrastructure_config', 'application_code']

    hyps: list[dict[str, Any]] = []
    seen_domains: set[str] = set()
    for d in top_domains:
        seen_domains.add(d)
        label = DOMAIN_RULES.get(d, {}).get('label', d.replace('_', ' '))
        hyps.append({
            'hypothesis_id': f'hyp-{len(hyps) + 1}',
            'statement': f"{label} affecting {signal.get('component', 'target service')}",
            'failure_domain': d,
            'status': 'unresolved',
            'supporting_evidence_ids': [],
            'contradicting_evidence_ids': [],
            'rationale': 'Generated from initial telemetry signals; awaiting full evidence correlation.',
            'confidence_impact': 'Pending evaluation',
        })

    # Always include transient/false alarm & competing change hypothesis so we explicitly test & reject them
    hyps.append({
        'hypothesis_id': f'hyp-{len(hyps) + 1}',
        'statement': 'Transient telemetry spike or false alarm without sustained service degradation',
        'failure_domain': 'unknown',
        'status': 'unresolved',
        'supporting_evidence_ids': [],
        'contradicting_evidence_ids': [],
        'rationale': 'Baseline alternative hypothesis checked against sustained error and health telemetry.',
        'confidence_impact': 'Pending evaluation',
    })
    if 'infrastructure_config' not in seen_domains:
        hyps.append({
            'hypothesis_id': f'hyp-{len(hyps) + 1}',
            'statement': 'Recent runtime configuration or infrastructure resource modification',
            'failure_domain': 'infrastructure_config',
            'status': 'unresolved',
            'supporting_evidence_ids': [],
            'contradicting_evidence_ids': [],
            'rationale': 'Competing operational change hypothesis.',
            'confidence_impact': 'Pending evaluation',
        })

    for j, prop in enumerate(model_proposals[:3]):
        hyps.append({
            'hypothesis_id': f'hyp-model-{j + 1}',
            'statement': prop,
            'failure_domain': 'unknown',
            'status': 'unresolved',
            'supporting_evidence_ids': [],
            'contradicting_evidence_ids': [],
            'rationale': 'Candidate generated by configured LLM provider; subject to deterministic evidence verification.',
            'confidence_impact': 'Unverified until evidence match',
        })

    return hyps


def evaluate_hypotheses_against_evidence(
    hypotheses: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
    detection: dict[str, Any],
    domain_scores: dict[str, float],
) -> list[dict[str, Any]]:
    outcome = detection['outcome']
    classification = detection['classification']
    error_ids = [e['evidence_id'] for e in evidence if is_error_record(e)]
    healthy_ids = [e['evidence_id'] for e in evidence if is_healthy_record(e)]
    all_ids = [e['evidence_id'] for e in evidence]

    def match_evidence_for_domain(domain: str) -> list[str]:
        rule = DOMAIN_RULES.get(domain)
        if not rule:
            return []
        matched = []
        for ev in evidence:
            txt = f"{ev.get('source_name', '')} {excerpt_text(ev)}".lower()
            stype = ev.get('source_type', '')
            if stype in rule['source_types'] or any(kw in txt for kw, _ in rule['keywords']):
                matched.append(ev['evidence_id'])
        return matched

    for h in hypotheses:
        dom = h['failure_domain']
        h['contradicting_evidence_ids'] = []
        if h['hypothesis_id'].startswith('hyp-model-'):
            candidates = score_domains([], {'title': h['statement']})
            best = max(candidates, key=candidates.get)
            h['failure_domain'] = best if candidates[best] > 0 else 'unknown'
            h['supporting_evidence_ids'] = match_evidence_for_domain(h['failure_domain'])
            h['rationale'] = 'Model hypothesis. Related observations do not independently verify its specific mechanism.'
            h['status'] = 'unresolved'
            continue
        if outcome == 'false_alarm':
            if dom == 'unknown' and 'transient' in h['statement'].lower():
                h['supporting_evidence_ids'] = healthy_ids or all_ids
                h['contradicting_evidence_ids'] = []
                h['status'] = 'supported'
                h['rationale'] = 'Confirmed by recovery to baseline and normal concurrent health checks.'
                h['confidence_impact'] = 'Primary supported explanation'
            else:
                h['supporting_evidence_ids'] = []
                h['contradicting_evidence_ids'] = healthy_ids
                h['status'] = 'rejected' if healthy_ids else 'unresolved'
                h['rationale'] = 'Rejected: concurrent health checks remained normal and no sustained failures occurred.'
                h['confidence_impact'] = 'Eliminated by healthy probe evidence'
        elif outcome == 'uncertain':
            h['supporting_evidence_ids'] = match_evidence_for_domain(dom)
            h['status'] = 'unresolved'
            h['rationale'] = 'Insufficient corroborating evidence to confirm or refute this hypothesis.'
            h['confidence_impact'] = 'Unresolved due to sparse telemetry'
        else:
            if dom == 'unknown' and 'transient' in h['statement'].lower():
                h['supporting_evidence_ids'] = healthy_ids
                h['contradicting_evidence_ids'] = error_ids
                h['status'] = 'rejected' if error_ids else 'unresolved'
                h['rationale'] = (
                    f'Rejected: {len(error_ids)} corroborated error/anomaly record(s) contradict a transient false alarm.'
                    if error_ids
                    else 'Awaiting additional corroboration.'
                )
                h['confidence_impact'] = 'Rejected by error evidence' if error_ids else 'Pending'
            elif dom == classification:
                matched = match_evidence_for_domain(dom)
                h['supporting_evidence_ids'] = matched or error_ids or all_ids
                h['contradicting_evidence_ids'] = healthy_ids
                h['status'] = 'supported' if h['supporting_evidence_ids'] else 'unresolved'
                h['rationale'] = (
                    f"Supported by {len(h['supporting_evidence_ids'])} domain-aligned record(s) "
                    f"(domain score {domain_scores.get(dom, 0):.1f})"
                    + (f'; tempered by {len(healthy_ids)} conflicting healthy observation(s).' if healthy_ids else '.')
                )
                h['confidence_impact'] = 'Primary supported root-cause hypothesis'
            else:
                matched = match_evidence_for_domain(dom)
                if matched and domain_scores.get(dom, 0) >= 3.0:
                    h['supporting_evidence_ids'] = matched
                    h['status'] = 'unresolved'
                    h['rationale'] = 'Secondary contributing factor observed, but weaker evidence fit than primary diagnosis.'
                    h['confidence_impact'] = 'Secondary / contributing signal'
                else:
                    h['supporting_evidence_ids'] = matched
                    h['contradicting_evidence_ids'] = [i for i in error_ids if i not in matched][:2]
                    h['status'] = 'rejected' if (not matched and error_ids) else 'unresolved'
                    h['rationale'] = (
                        'Rejected: retrieved logs, metrics, and change artifacts do not implicate this failure domain.'
                        if not matched and error_ids
                        else 'Insufficient direct evidence to confirm or eliminate.'
                    )
                    h['confidence_impact'] = 'Low alignment with retrieved evidence'

    return hypotheses


def _extract_artifacts(evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    artifacts = []
    for e in evidence:
        ex = e.get('excerpt')
        if isinstance(ex, dict) and ('path' in ex or 'current_snippet' in ex or 'commit_sha' in ex):
            artifacts.append({'evidence_id': e['evidence_id'], 'resource': e.get('resource_ref'), **ex})
    return artifacts


def _unified_diff(path: str, old_text: Optional[str], new_text: Optional[str]) -> Optional[str]:
    if not old_text or not new_text:
        return None
    diff = difflib.unified_diff(
        old_text.splitlines(),
        new_text.splitlines(),
        fromfile=f'a/{path}',
        tofile=f'b/{path}',
        lineterm='',
    )
    rendered = '\n'.join(diff)
    return rendered or None


def build_diagnosis_payload(
    signal: dict[str, Any],
    detection: dict[str, Any],
    evidence: list[dict[str, Any]],
    hypotheses: list[dict[str, Any]],
    dependencies: dict[str, Any],
) -> dict[str, Any]:
    outcome = detection['outcome']
    domain = detection['classification']
    comp = detection.get('origin_component') or detection['first_affected_component']
    evidence = [e for e in evidence if not e.get('prompt_injection_detected')]
    ids = [e['evidence_id'] for e in evidence]
    contradictory = [e['evidence_id'] for e in evidence if is_healthy_record(e)]
    contradictions = [] if outcome == 'false_alarm' else contradictory
    domain_support = {ref for h in hypotheses if h['status'] == 'supported' for ref in h['supporting_evidence_ids']}
    support = [e['evidence_id'] for e in evidence if e['evidence_id'] not in contradictions
               and e['source_type'] not in ('service_map', 'service_dependency')
               and (is_error_record(e) or e['evidence_id'] in domain_support or
                    (outcome == 'false_alarm' and e['source_type'] == 'http_probe'))]

    evidence_by_id = {e['evidence_id']: e for e in evidence}
    supporting_records = [evidence_by_id[i] for i in support]
    strength = sum(SOURCE_RELIABILITY.get(e['source_type'], 0.55) for e in supporting_records) / max(1, len(supporting_records))
    live_sources = {e['source_name'] for e in supporting_records if not e['simulated']}
    independent_sources = len(live_sources) if live_sources else (1 if supporting_records else 0)
    coverage = min(1.0, len(supporting_records) / 5.0)
    corroboration = min(1.0, independent_sources / 3.0)
    consistency = 1.0 - (len(contradictions) / max(1, len(evidence)))
    artifacts = _extract_artifacts(evidence)
    probe = _extract_http_probe(evidence)
    has_pasted_logs = any(e.get('source_name') == 'pasted_logs' for e in evidence)

    if outcome == 'uncertain':
        confidence = min(35, 22 + 3 * len(evidence))
    elif not evidence:
        confidence = 15
    else:
        confidence = round(100 * (0.35 * strength + 0.25 * coverage + 0.25 * corroboration + 0.15 * consistency))
        if outcome == 'incident' and artifacts:
            confidence += 3
        if probe:
            latency = probe.get('latency_ms')
            status_code = probe.get('status_code')
            if probe.get('error'):
                confidence += 2
            elif isinstance(status_code, int) and status_code >= 500:
                confidence += 3
            elif isinstance(status_code, int) and status_code >= 400:
                confidence -= 2
            elif isinstance(status_code, int) and status_code < 400 and isinstance(latency, (int, float)):
                if float(latency) < 450:
                    confidence += 4
                elif float(latency) >= 1200:
                    confidence -= 9
                elif float(latency) >= 500:
                    confidence -= 4
            if has_pasted_logs:
                confidence += 6

    confidence = max(0, confidence - 8 * len(contradictions))
    if evidence and all(e['simulated'] for e in evidence):
        confidence = min(confidence, 70)
    elif evidence:
        confidence = max(5, min(95, confidence))

    if outcome == 'incident' and domain == 'unknown':
        confidence = min(44, confidence)
    if len(support) < 2:
        confidence = min(44, confidence)
    # Sort evidence chronologically to build an evidence-grounded causal chain
    ordered_ev = sorted(
        evidence,
        key=lambda e: e.get('event_timestamp') or e.get('retrieved_at') or '',
    )
    errors = [e for e in ordered_ev if is_error_record(e)]
    errors.sort(key=lambda e: (e['resource_ref'] != comp, e['source_type'] in ('metric','pipeline_run'),
                               -score_domains([e], {}).get(domain, 0)))
    if outcome == 'false_alarm':
        if probe and isinstance(probe.get('status_code'), int) and probe['status_code'] < 400:
            root_cause = (
                f'Live read-only check confirmed {comp} is healthy '
                f'(HTTP {probe["status_code"]} in {probe.get("latency_ms")}ms); no outage or degradation observed.'
            )
        else:
            root_cause = (
                f'Likely false alarm on {comp}. Health or recovery records show no sustained degradation.'
            )
    elif outcome == 'uncertain':
        root_cause = (
            f'Inconclusive anomaly on {comp}: available telemetry is too sparse to establish a verified root cause '
            'without additional logs, traces, or adjacent metric samples.'
        )
    elif evidence:
        domain_title = DOMAIN_RULES.get(domain, {}).get('label', domain.replace('_', ' '))
        lead = errors[0]
        label = domain_title if domain != 'unknown' else 'Unclassified failure'
        root_cause = f"{label} on {comp}. {excerpt_text(lead)[:350]} [{lead['evidence_id']}]"
        relevant = [e for e in supporting_records if e['source_name'] == 'repository_artifact'
                    and isinstance(e['excerpt'], dict) and e['resource_ref'] == comp and e['source_type'] in ('configuration_snapshot','sql_artifact','code_snippet','schema_snapshot')]
        if relevant and domain != 'unknown':
            item = relevant[0]
            detail = item['excerpt'].get('summary') or item['excerpt'].get('path')
            if detail:
                root_cause += f" Related snapshot: {detail} [{item['evidence_id']}]"
        if domain == 'unknown' or len(support) < 2 or (probe and not has_pasted_logs):
            root_cause += ' The underlying mechanism remains unverified.'
        if contradictions:
            root_cause += ' (Conflicting healthy probe observations require targeted verification.)'
    else:
        root_cause = f'An abnormal signal was received for {comp}, but no source evidence was available to establish a root cause.'

    reasons = [
        f'{len(support)} supporting record(s); mean evidence-strength rating {strength:.2f}.',
        f'{independent_sources} independent source cluster(s) corroborate the claim.',
        f'Evidence consistency is {consistency:.0%}; {len(contradictions)} contradictory record(s).',
    ]
    if probe and isinstance(probe.get('latency_ms'), (int, float)):
        lat = float(probe['latency_ms'])
        if probe.get('status_code') and probe['status_code'] < 400:
            if lat < 450:
                reasons.append(f'Live probe responded rapidly ({lat}ms < 450ms baseline), raising healthy-check confidence (+4).')
            elif lat >= 1200:
                reasons.append(f'Live probe latency ({lat}ms >= 1200ms) adds edge uncertainty without internal server logs (-9).')
            elif lat >= 500:
                reasons.append(f'Live probe latency ({lat}ms >= 500ms) applies a moderate TTFB adjustment (-4).')
    if has_pasted_logs and probe:
        reasons.append('Corroborating application/server logs increased multi-source confidence (+6).')
    if contradictions:
        reasons.append('Applied an 8-point confidence penalty per contradictory observation.')
    if evidence and all(e['simulated'] for e in evidence):
        reasons.append('Synthetic bundle evidence caps confidence at 70; live telemetry corroboration is absent.')
    if len(support) < 2:
        reasons.append('Confidence remains conservative because independent corroboration is limited.')

    band = 'high' if confidence >= 75 and len(support) >= 3 and independent_sources >= 2 else ('medium' if confidence >= 45 else 'low')

    missing: list[str] = []
    if outcome == 'incident' and not errors:
        missing.append('No error event available.')
    if domain == 'unknown' and outcome == 'incident':
        missing.append('A mechanism linking these symptoms to a specific failure class. Collect service traces and recent changes.')
        reasons.append('Unclassified failure limits confidence to 44.')
    if len(support) < 3:
        missing.append('Additional independent metric, log, or trace observations across the incident window.')
    if evidence and all(e['simulated'] for e in evidence):
        missing.append('Live telemetry (website URL probe or live service logs) was not supplied; only synthetic bundle records were used.')
    if contradictions:
        missing.append('Disambiguation of why worker errors occurred while concurrent synthetic health checks reported OK.')
    if outcome == 'incident' and domain == 'sql_transformation':
        missing.append('Confirm the intended aggregation grain and expected control totals with the report owner.')
    if not _extract_artifacts(evidence) and outcome == 'incident':
        missing.append('Repository configuration, code diff, or deployment manifest snapshot for exact patch targeting.')

    affected_components = [n['id'] for n in dependencies.get('nodes', []) if n.get('affected')]
    causal_chain = [f"Signal at {detection['first_affected_component']}: {detection.get('symptom', '')}"]
    for e in ordered_ev:
        if e['evidence_id'] in support or e['evidence_id'] in contradictions:
            ts = e.get('event_timestamp') or 'time unavailable'
            causal_chain.append(f"[{e['evidence_id']}] {ts} · {e['resource_ref']} · {excerpt_text(e)[:300]}")
    for edge in dependencies.get('edges', []):
        if edge['source'] in affected_components:
            state = 'also abnormal' if edge['target'] in affected_components else 'exposure only'
            causal_chain.append(f"[{edge['evidence_id']}] {edge['source']} → {edge['target']} ({edge['label']}, {state}).")

    alternative_hyps = [
        {
            'hypothesis_id': h['hypothesis_id'],
            'statement': h['statement'],
            'status': h['status'],
            'rationale': h['rationale'],
        }
        for h in hypotheses
        if h['status'] != 'supported'
    ]

    return {
        'root_cause': root_cause,
        'symptom': detection.get('symptom', ''),
        'causal_chain': causal_chain,
        'confidence_score': confidence,
        'confidence_band': band,
        'confidence_reasons': reasons,
        'supporting_evidence_ids': support,
        'contradicting_evidence_ids': contradictions,
        'missing_information': missing,
        'unresolved_hypotheses': [h['statement'] for h in hypotheses if h['status'] == 'unresolved'],
        'affected_components': affected_components,
        'alternative_hypotheses': alternative_hyps,
    }


def _extract_http_probe(evidence: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    for e in evidence:
        if e.get('source_type') == 'http_probe' and isinstance(e.get('excerpt'), dict):
            return {'resource': e.get('resource_ref'), **e['excerpt']}
    return None


def _propose_timeout_backoff_config(snippet: Optional[str]) -> Optional[str]:
    if not snippet:
        return None
    updated = re.sub(
        r'(\b(?:read_)?timeout_seconds\s*:\s*)(\d+)',
        lambda m: f'{m.group(1)}{min(120, max(30, int(m.group(2)) * 3))}',
        snippet,
    )
    updated = re.sub(
        r'(backoff_strategy\s*:\s*)none\b',
        r'\1exponential_jitter',
        updated,
    )
    updated = re.sub(
        r'(acquire_timeout_ms\s*:\s*)(\d+)',
        lambda m: f'{m.group(1)}{min(10000, max(2000, int(m.group(2)) * 4))}',
        updated,
    )
    updated = re.sub(
        r'(circuit_breaker_enabled\s*:\s*)false\b',
        r'\1true',
        updated,
    )
    return updated if updated != snippet else None


def _propose_schema_contract_fix(current_snippet: Optional[str], previous_snippet: Optional[str]) -> Optional[str]:
    try:
        curr = json.loads(current_snippet) if current_snippet else None
        prev = json.loads(previous_snippet) if previous_snippet else None
    except (TypeError, ValueError):
        return previous_snippet
    if isinstance(curr, dict) and isinstance(prev, dict):
        merged: dict[str, Any] = {}
        for key in list(prev.keys()) + [k for k in curr.keys() if k not in prev]:
            p_val = prev.get(key)
            c_val = curr.get(key)
            if key in prev and key in curr and p_val != c_val:
                merged[key] = f'{p_val}|{c_val}_coercible'
            else:
                merged[key] = curr[key] if key in curr else prev[key]
        return json.dumps(merged)
    return previous_snippet


def _propose_sql_group_by_fix(sql: Optional[str], previous_sql: Optional[str]) -> Optional[str]:
    if not sql or re.search(r'\b(order by|having|limit|union|window|offset|with)\b', sql, re.I):
        return None
    sel_match = re.search(r'\bSELECT\s+(.*?)\s+FROM\b', sql, flags=re.IGNORECASE | re.DOTALL)
    grp_match = re.search(r'(\bGROUP\s+BY\s+)([^;\n]+)(;?)', sql, flags=re.IGNORECASE)
    if not sel_match or not grp_match:
        return None
    raw_cols = [c.strip() for c in sel_match.group(1).split(',') if c.strip()]
    existing = [g.strip() for g in grp_match.group(2).split(',') if g.strip()]
    existing_norm = {e.lower() for e in existing}
    agg_re = re.compile(r'\b(count|sum|avg|min|max|array_agg|string_agg|coalesce)\s*\(', re.IGNORECASE)
    missing: list[str] = []
    for col in raw_cols:
        base_col = re.sub(r'\s+AS\s+\w+\s*$', '', col, flags=re.IGNORECASE).strip()
        if agg_re.search(base_col) or '(' in base_col or base_col == '*':
            continue
        if base_col.lower() not in existing_norm and base_col.split('.')[-1].lower() not in existing_norm:
            missing.append(base_col)
    if not missing or not all(re.fullmatch(r'[A-Za-z_]\w*(?:\.\w+)?', col) for col in existing + missing):
        return None
    new_group = ', '.join(existing + missing)
    return sql[:grp_match.start()] + f'{grp_match.group(1)}{new_group}{grp_match.group(3)}' + sql[grp_match.end():]


def _propose_rate_limit_config(snippet: Optional[str]) -> Optional[str]:
    if not snippet:
        return None
    updated = re.sub(
        r'(max_retries\s*:\s*)(\d+)',
        lambda m: f'{m.group(1)}{min(3, max(1, int(m.group(2)) // 3)) if int(m.group(2)) > 3 else m.group(2)}',
        snippet,
    )
    updated = re.sub(
        r'(backoff_ms\s*:\s*)(\d+)',
        lambda m: f'{m.group(1)}{max(1000, int(m.group(2)) * 10) if int(m.group(2)) < 1000 else m.group(2)}',
        updated,
    )
    updated = re.sub(
        r'(respect_retry_after\s*:\s*)false\b',
        r'\1true',
        updated,
    )
    return updated if updated != snippet else None


def build_remediation_recommendation(
    signal: dict[str, Any],
    detection: dict[str, Any],
    diagnosis: dict[str, Any],
    evidence: list[dict[str, Any]],
) -> RemediationRecommendation:
    outcome = detection['outcome']
    domain = detection['classification']
    comp = detection.get('origin_component') or detection['first_affected_component']
    artifacts = [a for a in _extract_artifacts(evidence) if a['resource'] == comp and a['path']
                 and '[REDACTED]' not in str(a)]
    expected_kind = {'sql_transformation':'sql_artifact', 'schema_contract':'schema_snapshot', 'application_code':'code_snippet'}.get(domain, 'configuration_snapshot')
    artifacts = [a for a in artifacts if (a.get('artifact_type') or 'configuration_snapshot') == expected_kind]
    if len(artifacts) > 1:
        artifacts = [a for a in artifacts if any(a['path'] in excerpt_text(e) for e in evidence if is_error_record(e))]
        if len(artifacts) != 1:
            artifacts = []
    art = artifacts[0] if artifacts else {}
    target_path = art.get('path')
    current_snippet = art.get('current_snippet')
    previous_snippet = art.get('previous_snippet')
    commit_sha = art.get('commit_sha')
    probe = _extract_http_probe(evidence)
    evidence_blob = ' '.join(excerpt_text(e).lower() for e in evidence)

    affected_targets = [t for t in [comp, target_path] if t]
    current_state = (
        current_snippet
        if current_snippet
        else (excerpt_text(evidence[0]) if evidence else 'Unavailable from current evidence — no configuration or state snapshot retrieved.')
    )

    if outcome == 'false_alarm':
        if probe and isinstance(probe.get('status_code'), int) and probe['status_code'] < 400:
            return RemediationRecommendation(
                recommendation_id='rem-' + uuid4().hex[:8],
                action=f'No remediation needed; {comp} responded HTTP {probe["status_code"]} OK in {probe.get("latency_ms")}ms.',
                affected_files_or_services=affected_targets,
                current_observed_state=current_state,
                proposed_state=f'{comp} continues serving HTTP {probe["status_code"]} within baseline latency.',
                proposed_changes=[
                    ProposedChange(
                        target=str(probe.get('url') or comp),
                        change_type='no_change_verified_healthy',
                        current_state=f'HTTP {probe["status_code"]} OK ({probe.get("latency_ms")}ms)',
                        proposed_state='No code or infrastructure change required.',
                        patch_preview=None,
                    )
                ],
                proposed_patch=None,
                justification=f'Live read-only HTTP probe returned {probe["status_code"]} OK in {probe.get("latency_ms")}ms with no errors observed.',
                minimal_remediation_rationale='No issue was detected during the live check; avoiding unnecessary changes prevents risk.',
                alternative_options=[
                    'Paste raw server or browser console logs if a client-side or backend-only issue is suspected.',
                ],
            )
        return RemediationRecommendation(
            recommendation_id='rem-' + uuid4().hex[:8],
            action=f'No code or infrastructure change recommended; review alert threshold hysteresis on {comp}.',
            affected_files_or_services=affected_targets,
            current_observed_state=current_state,
            proposed_state='Require consecutive anomalous samples (e.g., 2-of-3 evaluation windows) before paging.',
            proposed_changes=[
                ProposedChange(
                    target=f'{comp} alert monitor policy',
                    change_type='alert_rule_review',
                    current_state='Single-sample latency alert or healthy live probe without sustained degradation.',
                    proposed_state='Evaluate multi-sample sustained threshold before firing high-urgency alert.',
                    patch_preview=None,
                )
            ],
            proposed_patch=None,
            justification='Health checks remained normal or returned within baseline; modifying production services would introduce unnecessary risk.',
            minimal_remediation_rationale='Avoids any service restart, deployment, or configuration mutation for a healthy/transient signal.',
            alternative_options=[
                'Keep existing alert rule unchanged and log occurrence as transient noise.',
                'Add synthetic canary correlation check before alert escalation.',
            ],
        )

    if outcome == 'uncertain' or (diagnosis['contradicting_evidence_ids'] and not probe):
        return RemediationRecommendation(
            recommendation_id='rem-' + uuid4().hex[:8],
            action=f'Collect read-only diagnostic logs, recent deployment history, and adjacent metric samples for {comp} before altering configuration.',
            affected_files_or_services=affected_targets,
            current_observed_state=current_state,
            proposed_state='Sufficient multi-source observability collected to confirm or refute sustained degradation.',
            proposed_changes=[
                ProposedChange(
                    target=f'{comp} observability scope',
                    change_type='diagnostic_collection',
                    current_state='The available records do not establish a consistent failure mechanism.',
                    proposed_state='Gather read-only application logs, pod/process health, and recent deployment commits.',
                    patch_preview=None,
                )
            ],
            proposed_patch=None,
            justification='Available evidence is insufficient to justify a safe configuration or code mutation.',
            minimal_remediation_rationale='Prevents blind remediation on unverified telemetry; strictly limits action to read-only inspection.',
            alternative_options=[
                'Wait for the next scheduled metric scrape window and re-evaluate.',
                'Provide a target website URL, raw error logs, or full telemetry bundle and re-investigate.',
            ],
        )

    # Live HTTP website/endpoint probe grounded recommendations (never fall back to synthetic bundle text!)
    if probe:
        url = probe.get('url') or comp
        status = probe.get('status_code')
        latency = probe.get('latency_ms')
        err_text = probe.get('error')
        if err_text:
            return RemediationRecommendation(
                recommendation_id='rem-' + uuid4().hex[:8],
                action=f'Inspect DNS records, TLS certificates, and network ingress reachability for {url}.',
                affected_files_or_services=[comp, str(url)],
                current_observed_state=str(err_text),
                proposed_state=f'{url} resolves cleanly and completes TLS/HTTP handshake within baseline latency.',
                proposed_changes=[
                    ProposedChange(
                        target=str(url),
                        change_type='connectivity_and_dns_verification',
                        current_state=str(err_text),
                        proposed_state='Verify DNS A/CNAME records, TLS certificate validity, and origin listener health.',
                        patch_preview=None,
                    )
                ],
                proposed_patch=None,
                justification=f'Read-only live HTTP probe failed to reach {url}: {err_text}',
                minimal_remediation_rationale='Targets network/DNS/TLS verification without altering application source code.',
                alternative_options=[
                    'Check domain registrar / DNS propagation and firewall rules.',
                    'Test origin health directly from an authorized internal bastion.',
                ],
            )
        if status == 404:
            return RemediationRecommendation(
                recommendation_id='rem-' + uuid4().hex[:8],
                action=f'Verify the URL path, repository visibility/access, or routing rules for {url} (returned HTTP 404 Not Found).',
                affected_files_or_services=[comp, str(url)],
                current_observed_state=f'HTTP GET {url} returned status 404 Not Found in {latency}ms.',
                proposed_state=f'Expected route or resource at {url} exists and returns HTTP 200 (or private access is properly authenticated).',
                proposed_changes=[
                    ProposedChange(
                        target=str(url),
                        change_type='route_or_visibility_check',
                        current_state=f'HTTP 404 returned for {url}',
                        proposed_state='Confirm exact URL spelling, repository/resource public visibility, or web router rule.',
                        patch_preview=None,
                    )
                ],
                proposed_patch=None,
                justification=f'Live read-only HTTP probe observed HTTP 404 Not Found at {url} in {latency}ms (no server crash or timeout detected).',
                minimal_remediation_rationale='No code/infrastructure mutation is warranted until the route spelling, deployment path, or private-repository access is verified.',
                alternative_options=[
                    'If this is a private GitHub repository or protected path, verify visibility or configure read-only authentication.',
                    'Check web framework router / reverse-proxy path configuration for typos or missing rewrite rules.',
                ],
            )
        if status in (401, 403):
            return RemediationRecommendation(
                recommendation_id='rem-' + uuid4().hex[:8],
                action=f'Verify authentication credentials, access token scope, or IP/WAF policy on {url} (returned HTTP {status}).',
                affected_files_or_services=[comp, str(url)],
                current_observed_state=f'HTTP GET {url} returned status {status} in {latency}ms.',
                proposed_state=f'Authorized requests to {url} pass authentication/WAF checks and return HTTP 200.',
                proposed_changes=[],
                proposed_patch=None,
                justification=f'Live read-only HTTP probe received HTTP {status} from {url}.',
                minimal_remediation_rationale='Inspects access rules and credentials without loosening global security policies.',
                alternative_options=[
                    'Verify bearer token / session permissions for the requested endpoint.',
                    'Inspect CDN/WAF rules blocking automated read-only User-Agent probes.',
                ],
            )
        if status == 429:
            return RemediationRecommendation(
                recommendation_id='rem-' + uuid4().hex[:8],
                action=f'Throttle request concurrency and honor Retry-After headers when calling {url} (returned HTTP 429).',
                affected_files_or_services=[comp, str(url)],
                current_observed_state=f'HTTP GET {url} returned 429 Too Many Requests in {latency}ms.',
                proposed_state='Client callers enforce exponential backoff and rate-limit compliance.',
                proposed_changes=[],
                proposed_patch=None,
                justification=f'Live probe observed HTTP 429 throttling from {url}.',
                minimal_remediation_rationale='Reduces upstream request pressure from callers without server changes.',
                alternative_options=[
                    'Enable response caching for repeated GET lookups.',
                    'Review rate-limit tier quotas on the target service.',
                ],
            )
        if isinstance(status, int) and status >= 500:
            return RemediationRecommendation(
                recommendation_id='rem-' + uuid4().hex[:8],
                action=f'Inspect server application logs, upstream dependencies, and hosting health for {url} (returned HTTP {status}).',
                affected_files_or_services=[comp, str(url)],
                current_observed_state=f'HTTP GET {url} returned HTTP {status} in {latency}ms.',
                proposed_state=f'{url} passes origin health checks and serves HTTP 200 OK.',
                proposed_changes=[],
                proposed_patch=None,
                justification=f'Live read-only HTTP probe recorded server-side failure HTTP {status} at {url}.',
                minimal_remediation_rationale='Prioritizes inspecting live server logs and recent deployments before restarting or rolling back.',
                alternative_options=[
                    'Inspect recent deployment commits or container crash logs on the target host.',
                    'Verify downstream database/API connectivity from the target backend.',
                ],
            )

    # Domain-specific recommendations: driven dynamically from retrieved artifacts and evidence (no scenario-hardcoded literals)
    if domain == 'data_pipeline' and ('timeout' in evidence_blob or 'backoff' in evidence_blob or 'timed out' in evidence_blob):
        proposed_cfg = _propose_timeout_backoff_config(current_snippet)
        patch = _unified_diff(target_path or 'pipeline-config.yaml', current_snippet, proposed_cfg)
        return RemediationRecommendation(
            recommendation_id='rem-' + uuid4().hex[:8],
            action=f'Increase upstream extract read timeout and enable bounded exponential backoff in {target_path or comp}, after verifying upstream DB query health.',
            affected_files_or_services=affected_targets,
            current_observed_state=current_state,
            proposed_state=proposed_cfg or 'Higher read timeout with exponential_jitter backoff while investigating upstream source DB latency.',
            proposed_changes=[
                ProposedChange(
                    target=target_path or comp,
                    change_type='configuration_update',
                    current_state=current_state,
                    proposed_state=proposed_cfg or 'Increased extract timeout and exponential retry backoff.',
                    patch_preview=patch,
                )
            ],
            proposed_patch=patch,
            justification='Retrieved pipeline logs/config show extraction aborted on read timeout without exponential backoff.',
            minimal_remediation_rationale='Adjusts only client timeout/backoff parameters in extract configuration without altering schema, storage, or batch logic.',
            alternative_options=[
                'Temporarily reduce extract batch size to lower upstream query latency.',
                'Defer scheduled ingest run until upstream source DB latency returns to baseline.',
            ],
        )

    if domain == 'schema_contract' and (
        any(e.get('source_type') == 'schema_snapshot' for e in evidence)
        or 'type mismatch' in evidence_blob
        or 'schema' in evidence_blob
    ):
        proposed_contract = _propose_schema_contract_fix(current_snippet, previous_snippet)
        patch = _unified_diff(target_path or 'schema_contract.json', current_snippet or previous_snippet, proposed_contract)
        return RemediationRecommendation(
            recommendation_id='rem-' + uuid4().hex[:8],
            action=f'Coordinate with upstream producer to restore compatible field types or stage a backward-compatible schema migration in {target_path or comp}.',
            affected_files_or_services=affected_targets,
            current_observed_state=current_state,
            proposed_state=proposed_contract or 'Producer and consumer contracts aligned with non-breaking schema evolution.',
            proposed_changes=[
                ProposedChange(
                    target=target_path or comp,
                    change_type='schema_contract_alignment',
                    current_state=current_state,
                    proposed_state='Align producer payload schema with published contract before replaying DLQ batches.',
                    patch_preview=patch,
                )
            ],
            proposed_patch=patch,
            justification='Contract checks indicate a compatibility problem. The diff illustrates a coercion policy, subject to schema-owner review.',
            minimal_remediation_rationale='Prevents corrupting downstream tables by validating contract compatibility before replaying DLQ records.',
            alternative_options=[
                'Roll back upstream producer schema release.',
                'Add strict type-validation shim and quarantine incompatible records.',
            ],
        )

    if domain == 'sql_transformation' and ('group by' in evidence_blob or 'not grouped' in evidence_blob or 'neither grouped' in evidence_blob):
        fixed_sql = _propose_sql_group_by_fix(current_snippet, previous_snippet)
        patch = _unified_diff(target_path or 'transform.sql', current_snippet, fixed_sql)
        return RemediationRecommendation(
            recommendation_id='rem-' + uuid4().hex[:8],
            action=f'Fix SQL GROUP BY / compilation error in {target_path or comp}' + (f' (or revert commit {commit_sha}).' if commit_sha else '.'),
            affected_files_or_services=affected_targets,
            current_observed_state=current_state,
            proposed_state=fixed_sql or 'All non-aggregated SELECT columns properly grouped or aggregated.',
            proposed_changes=[
                ProposedChange(
                    target=target_path or comp,
                    change_type='sql_fix',
                    current_state=current_state,
                    proposed_state=fixed_sql or 'Fix GROUP BY / SQL compilation error observed in query log.',
                    patch_preview=patch,
                )
            ],
            proposed_patch=patch,
            justification='Query log recorded a SQL compilation/grouping error.',
            minimal_remediation_rationale='Minimal SQL grouping correction preserves intended columns without altering table schemas.',
            alternative_options=[
                f'Revert commit {commit_sha or "recent SQL change"} to restore prior materialization.',
                'Use an explicit aggregation function if column-level grouping is unintended.',
            ],
        )

    if domain in ('gcp_service', 'service_degradation') and ('pool' in evidence_blob or 'circuit_breaker' in evidence_blob or '503' in evidence_blob or 'timeout' in evidence_blob):
        proposed_pool = _propose_timeout_backoff_config(current_snippet)
        patch = _unified_diff(target_path or 'pool.yaml', current_snippet, proposed_pool)
        return RemediationRecommendation(
            recommendation_id='rem-' + uuid4().hex[:8],
            action=f'Stabilize service pool/concurrency and inspect upstream dependency health for {comp}.',
            affected_files_or_services=affected_targets,
            current_observed_state=current_state,
            proposed_state='Bounded connection acquisition with circuit breaking and verified upstream capacity.',
            proposed_changes=[
                ProposedChange(
                    target=target_path or comp,
                    change_type='service_resilience_config',
                    current_state=current_state,
                    proposed_state=proposed_pool or 'Enable circuit breaking and tune connection concurrency.',
                    patch_preview=patch,
                )
            ],
            proposed_patch=patch,
            justification='Retrieved telemetry shows elevated 5xx/503 degradation or connection pool saturation.',
            minimal_remediation_rationale='Stabilizes backpressure before scaling upstream infrastructure.',
            alternative_options=[
                'Throttle worker/client concurrency to stay within upstream capacity.',
                'Scale upstream dependency limits after verifying resource headroom.',
            ],
        )

    if domain == 'auth_connectivity' and ('roles/' in evidence_blob or 'iam' in evidence_blob or '403' in evidence_blob or '401' in evidence_blob):
        patch = _unified_diff(target_path or 'iam.tf', current_snippet, previous_snippet)
        return RemediationRecommendation(
            recommendation_id='rem-' + uuid4().hex[:8],
            action=f'Restore least-privilege read permissions / credentials for {target_path or comp}.',
            affected_files_or_services=affected_targets,
            current_observed_state=current_state,
            proposed_state=previous_snippet or 'Workload identity / service credential includes required read-only permissions.',
            proposed_changes=[
                ProposedChange(
                    target=target_path or comp,
                    change_type='iam_binding_restore',
                    current_state=current_state,
                    proposed_state=previous_snippet or 'Restore required read-only role/credential binding.',
                    patch_preview=patch,
                )
            ],
            proposed_patch=patch,
            justification='Logs show HTTP 401/403 authorization rejections.',
            minimal_remediation_rationale='Restores only least-privilege read access without granting admin or write permissions.',
            alternative_options=[
                'Bind a narrower read-only role scoped strictly to required resources.',
                'Verify token/certificate expiration and recent IAM policy changes.',
            ],
        )

    if domain == 'infrastructure_config' and ('oomkilled' in evidence_blob or 'memory limit' in evidence_blob or 'exit code 137' in evidence_blob):
        patch = _unified_diff(target_path or 'values.yaml', current_snippet, previous_snippet)
        action_msg = (
            f'Restore memory limit above observed working set in {target_path or comp}.'
            if (previous_snippet or 'reduced' in evidence_blob or re.search(r'limits:\s*\n\s*memory:', current_snippet or ''))
            else f'Inspect container memory limits and OOMKilled pressure in {target_path or comp}.'
        )
        return RemediationRecommendation(
            recommendation_id='rem-' + uuid4().hex[:8],
            action=action_msg,
            affected_files_or_services=affected_targets,
            current_observed_state=current_state,
            proposed_state=previous_snippet or 'Memory requests/limits sized above steady-state working set.',
            proposed_changes=[
                ProposedChange(
                    target=target_path or comp,
                    change_type='resource_limit_restore',
                    current_state=current_state,
                    proposed_state=previous_snippet or 'Restore previous working memory limits.',
                    patch_preview=patch,
                )
            ],
            proposed_patch=patch,
            justification='Logs/metrics show OOMKilled / memory limit exhaustion.',
            minimal_remediation_rationale='Adjusts only runtime memory resource limits without changing application code.',
            alternative_options=[
                'Profile memory buffer usage if node memory headroom is constrained.',
                'Roll back the most recent runtime deployment manifest.',
            ],
        )

    if domain == 'api_dependency' and ('429' in evidence_blob or 'retry-after' in evidence_blob or 'rate limit' in evidence_blob):
        proposed_client = _propose_rate_limit_config(current_snippet)
        patch = _unified_diff(target_path or 'http_client.yaml', current_snippet, proposed_client)
        return RemediationRecommendation(
            recommendation_id='rem-' + uuid4().hex[:8],
            action=f'Configure client to honor Retry-After headers and bounded exponential backoff in {target_path or comp}.',
            affected_files_or_services=affected_targets,
            current_observed_state=current_state,
            proposed_state=proposed_client or 'respect_retry_after: true with bounded retries and exponential backoff.',
            proposed_changes=[
                ProposedChange(
                    target=target_path or comp,
                    change_type='rate_limit_backoff_config',
                    current_state=current_state,
                    proposed_state=proposed_client or 'Enable Retry-After compliance and reduce retry amplification.',
                    patch_preview=patch,
                )
            ],
            proposed_patch=patch,
            justification='Telemetry shows HTTP 429 rate-limit throttling from upstream API.',
            minimal_remediation_rationale='Stops retry-storm amplification from client configuration without requiring upstream quota changes.',
            alternative_options=[
                'Enable response caching for repeatable lookups.',
                'Request higher rate quota from upstream API provider.',
            ],
        )

    if domain == 'data_quality' and ('null rate' in evidence_blob or 'quality gate' in evidence_blob):
        return RemediationRecommendation(
            recommendation_id='rem-' + uuid4().hex[:8],
            action=f'Quarantine failing source records and inspect upstream producer while keeping {comp} quality gate intact.',
            affected_files_or_services=affected_targets,
            current_observed_state=current_state,
            proposed_state='Route failing records to quarantine while preserving validation checks.',
            proposed_changes=[
                ProposedChange(
                    target=target_path or comp,
                    change_type='quarantine_routing_review',
                    current_state=current_state,
                    proposed_state='Preserve data-quality gate and isolate offending upstream batch.',
                    patch_preview=None,
                )
            ],
            proposed_patch=None,
            justification='Quality gate detected rule threshold violation; relaxing the gate would risk downstream corruption.',
            minimal_remediation_rationale='Protects downstream data integrity by isolating bad input batches.',
            alternative_options=[
                'Notify upstream feed owner to remediate missing/invalid values before re-ingestion.',
                'Apply deterministic fallback mapping only with data governance sign-off.',
            ],
        )

    if domain == 'application_code' and ('typeerror' in evidence_blob or 'valueerror' in evidence_blob or 'keyerror' in evidence_blob or 'unhandled' in evidence_blob):
        patch = _unified_diff(target_path or 'handler.py', current_snippet, previous_snippet)
        return RemediationRecommendation(
            recommendation_id='rem-' + uuid4().hex[:8],
            action=f'Patch the unhandled exception in {target_path or comp}' + (f' (or roll back revision {commit_sha}).' if commit_sha else '.'),
            affected_files_or_services=affected_targets,
            current_observed_state=current_state,
            proposed_state=previous_snippet or 'Add explicit null/type guard at the failing handler path.',
            proposed_changes=[
                ProposedChange(
                    target=target_path or comp,
                    change_type='code_patch_review',
                    current_state=current_state,
                    proposed_state=previous_snippet or 'Guard null/invalid input before conversion.',
                    patch_preview=patch,
                )
            ],
            proposed_patch=patch,
            justification='Application logs pinpoint an unhandled exception in the code path.',
            minimal_remediation_rationale='Targeted guard resolves the exception without altering public API contracts.',
            alternative_options=[
                f'Roll back deployment {commit_sha or "recent release"} and re-verify in staging.',
                'Add strict request schema validation returning HTTP 400 for malformed payloads.',
            ],
        )

    # Evidence-grounded generic fallback for any other unseen error
    return RemediationRecommendation(
        recommendation_id='rem-' + uuid4().hex[:8],
        action=f'Investigate observed errors on {comp} using read-only service logs and recent change history before applying configuration changes.',
        affected_files_or_services=affected_targets,
        current_observed_state=current_state,
        proposed_state=f'{comp} error condition resolved and verified via read-only health/metric checks.',
        proposed_changes=[
            ProposedChange(
                target=comp,
                change_type='targeted_diagnostic_review',
                current_state=current_state,
                proposed_state='Inspect service logs, routing, and recent deployments via read-only telemetry.',
                patch_preview=None,
            )
        ],
        proposed_patch=None,
        justification=f'Grounded strictly in observed evidence on {comp}: {diagnosis.get("root_cause", "")[:240]}',
        minimal_remediation_rationale='Avoids speculative code or infrastructure changes when repository/config snapshots are absent.',
        alternative_options=[
            'Attach repository/config artifacts or paste raw application logs and re-investigate.',
            'Verify recent deployment logs on the affected service host.',
        ],
    )


def build_risk_assessment(
    detection: dict[str, Any],
    diagnosis: dict[str, Any],
    remediation: RemediationRecommendation,
    dependencies: dict[str, Any],
    bundle: dict[str, Any],
) -> RiskAssessment:
    outcome = detection['outcome']
    domain = detection['classification']
    severity = detection['severity']
    contradictions = diagnosis.get('contradicting_evidence_ids', [])
    affected_deps = sorted(
        {
            n['id']
            for n in dependencies.get('nodes', [])
            if n.get('id')
        }
    ) or [detection.get('first_affected_component', 'unknown')]

    if outcome == 'false_alarm':
        risk_level = 'Low'
        probability = 'Low for review only'
        prob_rat = 'No service or infrastructure mutation is proposed; only alert threshold review.'
        downtime = 'None expected (read-only / alert policy tuning only).'
        data_risk = 'None; no data pipeline or storage changes proposed.'
        sec_risk = 'None.'
    elif outcome == 'uncertain':
        risk_level = 'Low'
        probability = 'Low for evidence collection'
        prob_rat = 'Proposed action is strictly read-only evidence collection.'
        downtime = 'None expected from diagnostic retrieval.'
        data_risk = 'No mutation proposed; underlying incident risk remains unverified until evidence is gathered.'
        sec_risk = 'Ensure read-only least-privilege credentials when querying additional telemetry.'
    else:
        if domain in ('auth_connectivity', 'schema_contract') or severity == 'critical' or len(affected_deps) >= 3:
            risk_level = 'High'
        elif domain in ('data_quality', 'infrastructure_config', 'application_code', 'sql_transformation', 'gcp_service', 'service_degradation', 'api_dependency', 'data_pipeline'):
            risk_level = 'Medium'
        else:
            risk_level = 'Medium'
        if contradictions and risk_level == 'Low':
            risk_level = 'Medium'

        if diagnosis['confidence_score'] >= 65 and not contradictions:
            probability = 'Low to medium (qualitative estimate)'
        else:
            probability = 'Uncertain due to incomplete or conflicting evidence'
        prob_rat = (
            f"Derived qualitatively from confidence={diagnosis['confidence_score']}/100, "
            f"{len(contradictions)} contradiction(s), and {len(affected_deps)} connected component(s). "
            'Not calibrated against historical remediation outcomes.'
        )
        downtime = (
            'Brief rolling restart window possible if runtime config/code reload is applied by operator; exact duration unavailable without deployment orchestration telemetry.'
            if domain in ('infrastructure_config', 'application_code', 'api_dependency', 'gcp_service', 'service_degradation')
            else 'Minimal to none for pipeline/SQL/IAM update; exact impact depends on execution schedule.'
        )
        data_risk = (
            'High care required: do not bypass validation or replay unvalidated DLQ/quarantine records before verifying schema and idempotency.'
            if domain in ('schema_contract', 'data_quality', 'sql_transformation', 'data_pipeline')
            else 'Low direct data-loss risk; verify in-flight request draining during any operator restart.'
        )
        if domain == 'sql_transformation':
            data_risk = 'A new grouping column can split existing rows. Verify duplicate keys and control totals before publication.'
        sec_risk = (
            'Verify least-privilege scoping so only object read permissions (not write/admin) are restored.'
            if domain == 'auth_connectivity'
            else 'No credential elevation proposed; maintain existing secret redaction and least-privilege access.'
        )

    bctx = bundle.get('business_context') or {}
    biz_impact = (
        [f"{bctx.get('tier', 'Service tier unspecified')}: {bctx.get('impact_note')} (SLA: {bctx.get('sla_target', 'unspecified')})"]
        if bctx.get('impact_note')
        else ['Unavailable from technical telemetry — confirm business criticality, SLA penalty, and user exposure with service owner.']
    )

    op_impact = [
        f'Primary affected service: {detection.get("first_affected_component", "unknown")}.',
        f'Blast radius scope: {dependencies.get("blast_radius", "unknown")}.',
        f'Recommended change target(s): {", ".join(remediation.affected_files_or_services) or "unspecified"}.',
    ]

    assumptions = [
        'Remediation will be reviewed and manually executed by an authorized engineer outside TraceRoot AI.',
        'Staging/canary verification will precede production rollout where applicable.',
    ]
    if any('synthetic' in gap for gap in diagnosis.get('missing_information', [])):
        assumptions.append('Verify the simulated findings with production telemetry before planning a change.')

    unavailable = list(diagnosis.get('missing_information', []))
    if not bctx.get('impact_note'):
        unavailable.append('Business revenue/SLA impact figures are unavailable in bundle telemetry.')

    return RiskAssessment(
        risk_level=risk_level,
        probability=probability,
        probability_rationale=prob_rat,
        operational_impact=op_impact,
        affected_services_and_dependencies=affected_deps,
        possible_downtime=downtime,
        data_loss_or_integrity_risks=data_risk,
        security_implications=sec_risk,
        business_impact=biz_impact,
        assumptions=assumptions,
        unavailable_information=unavailable,
    )


def build_validation_and_rollback(
    detection: dict[str, Any],
    remediation: RemediationRecommendation,
    evidence: list[dict[str, Any]],
) -> tuple[ValidationDetails, RollbackDetails]:
    comp = detection.get('first_affected_component', 'unknown')
    domain = detection.get('classification', 'unknown')
    outcome = detection.get('outcome', 'incident')
    artifacts = [a for a in _extract_artifacts(evidence) if a.get('path') in remediation.affected_files_or_services]
    art = artifacts[0] if artifacts else {}
    prev_ref = art.get('previous_snippet') or (f"Revert commit {art['commit_sha']}" if art.get('commit_sha') else None)

    if outcome == 'false_alarm':
        val = ValidationDetails(
            pre_remediation_checks=[f'Confirm {comp} health checks and p95 latency remain within baseline over last 15 minutes (read-only).'],
            expected_result='Zero sustained error spikes; false-positive alert noise reduced.',
            test_cases=['Verify synthetic alert simulation triggers only when consecutive windows exceed threshold.'],
            health_checks=[f'GET {comp} /health returns HTTP 200 OK across consecutive probes.'],
            metrics_to_monitor=['p95_latency_ms', 'http_5xx_ratio'],
            log_conditions_to_verify=['Zero new ERROR/FATAL entries in application logs.'],
            acceptance_criteria=['No degradation observed for 30 minutes post-review.'],
            post_remediation_verification_steps=['Archive incident after human review sign-off.'],
        )
        rb = RollbackDetails(
            trigger_conditions=['Missed real latency degradation after alert threshold adjustment.'],
            previous_version_or_config='Prior single-sample alert rule definition (capture snapshot before editing).',
            rollback_steps=['Restore previous alert threshold evaluation window in monitoring configuration.'],
            rollback_risks=['Temporary return of transient alert noise.'],
            post_rollback_validation=['Verify alert evaluation returns to active state without error.'],
        )
        return val, rb

    if outcome == 'uncertain' or any(c.change_type in ('diagnostic_collection', 'targeted_diagnostic_review') for c in remediation.proposed_changes):
        return ValidationDetails(
            pre_remediation_checks=['Verify component identity and the incident time window.'],
            expected_result='Confirm or rule out the suspected fault using independent records.',
            health_checks=['Compare affected and healthy traffic for the same period.'],
            acceptance_criteria=['A second source corroborates the mechanism before any change is considered.'],
        ), RollbackDetails(
            trigger_conditions=['New evidence contradicts the working hypothesis.'],
            previous_version_or_config='No change proposed.',
            rollback_steps=['Withdraw the hypothesis and repeat read-only investigation.'])
    val = ValidationDetails(
        pre_remediation_checks=[
            f'Capture read-only snapshot of current configuration/version for {", ".join(remediation.affected_files_or_services)}.',
            f'Verify read-only baseline metrics and error logs for {comp} immediately prior to change.',
        ],
        expected_result=f'{comp} error rate returns to baseline and normal processing resumes without regressions.',
        test_cases=[
            f'Run staging/dry-run validation of proposed change for {domain.replace("_", " ")} before production apply.',
            'Verify edge cases (null fields / rate-limit headers / schema compatibility / memory headroom).',
        ],
        health_checks=[
            f'Verify {comp} readiness and liveness health endpoints return HTTP 200 OK.',
            'Confirm downstream dependent services report healthy intake.',
        ],
        metrics_to_monitor=[
            'Error rate (HTTP 4xx/5xx or failed job count)',
            'Throughput / successful records per minute',
            'p95 latency and resource utilization (memory/connections)',
        ],
        log_conditions_to_verify=[
            'Absence of recurring timeout / 403 / 429 / 503 / OOMKilled / compilation errors in service logs.',
            'Clean completion of next scheduled or test execution cycle.',
        ],
        acceptance_criteria=[
            'Error rate returns within 2x baseline for >= 15 consecutive minutes.',
            'Zero new data-quality or schema contract rejections.',
        ],
        post_remediation_verification_steps=[
            f'Observe {comp} metrics and logs for 15–30 minutes after human-applied change.',
            'Confirm downstream consumers clear any accumulated backlog cleanly.',
        ],
    )

    rb = RollbackDetails(
        trigger_conditions=[
            f'Error rate on {comp} increases or fails to recover within 10 minutes of change.',
            'New regressions appear in downstream consumers or resource exhaustion recurs.',
        ],
        previous_version_or_config=(
            prev_ref
            if prev_ref
            else 'Unavailable in retrieved evidence — operator must export current config/commit hash prior to applying change.'
        ),
        rollback_steps=[
            f'Restore previous configuration or code revision for {", ".join(remediation.affected_files_or_services)}.',
            'Perform controlled reload/rollout if required by deployment target.',
            'Pause replay/backfill tasks until baseline stability is confirmed.',
        ],
        rollback_risks=[
            'Reverting may re-expose the original failure mode until an alternate fix is prepared.',
            'Partial batches processed during the change window may require idempotency checks.',
        ],
        post_rollback_validation=[
            f'Verify {comp} returns to pre-change state with no new failure modes.',
            'Monitor health checks, logs, and queue depth for 15 minutes.',
        ],
    )
    if domain == 'sql_transformation':
        val.test_cases = ['Dry-run the proposed query against a staged partition.', 'Verify the intended aggregation grain with the report owner.']
        val.health_checks = ['Check the scheduler run and publication of a fresh partition.']
        val.acceptance_criteria = ['Query compiles and row counts match the agreed grain.', 'Control totals match the source and the next refresh meets the SLA.']
        rb.trigger_conditions.insert(0, 'Duplicate groups, changed totals or a failed dry run.')
    return val, rb


def assemble_approval_package(
    incident_id: str,
    detection: dict[str, Any],
    diagnosis: Diagnosis,
    initial_signal: dict[str, Any],
    evidence: list[dict[str, Any]],
    hypotheses: list[dict[str, Any]],
    dependencies: dict[str, Any],
    trace: list[dict[str, Any]],
    remediation: RemediationRecommendation,
    risk: RiskAssessment,
    validation: ValidationDetails,
    rollback: RollbackDetails,
    approval: Optional[ApprovalDecisionRecord] = None,
    approval_history: Optional[list[dict[str, Any]]] = None,
) -> ApprovalPackage:
    validation_summary = (
        validation.pre_remediation_checks[:2]
        + validation.health_checks[:1]
        + validation.metrics_to_monitor[:1]
        + validation.acceptance_criteria[:1]
    )
    rollback_summary = (
        [f'Trigger: {c}' for c in rollback.trigger_conditions[:2]]
        + [f'Restore: {rollback.previous_version_or_config}']
        + rollback.rollback_steps[:2]
    )

    pkg = ApprovalPackage(
        initial_signal=initial_signal,
        detection=detection,
        causal_chain=diagnosis.causal_chain,
        supporting_evidence_ids=diagnosis.supporting_evidence_ids,
        contradicting_evidence_ids=diagnosis.contradicting_evidence_ids,
        investigation_trace=trace,
        incident_id=incident_id,
        incident_summary=f"{detection.get('symptom', diagnosis.symptom)} (component: {detection.get('first_affected_component', 'unknown')}, outcome: {detection.get('outcome', 'unknown')})",
        failure_class=detection.get('classification', 'unknown'),
        severity=detection.get('severity', 'unknown'),
        outcome=detection.get('outcome', 'uncertain'),
        root_cause=diagnosis.root_cause,
        confidence=diagnosis.confidence_score,
        confidence_band=diagnosis.confidence_band,
        confidence_justification=diagnosis.confidence_reasons,
        affected_components=diagnosis.affected_components,
        incident_timeline=[
            {
                'timestamp': e['event_timestamp'],
                'source': e.get('source_name'),
                'type': e.get('source_type'),
                'resource': e.get('resource_ref'),
                'summary': excerpt_text(e),
                'evidence_id': e.get('evidence_id'),
            }
            for e in sorted((item for item in evidence if item.get('event_timestamp')),
                            key=lambda x: x['event_timestamp'])
        ],
        dependency_and_blast_radius=dependencies,
        evidence=evidence,
        hypotheses=hypotheses,
        missing_evidence_and_limitations=diagnosis.missing_information,
        recommended_remediation={
            'recommendation_id': remediation.recommendation_id,
            'action': remediation.action,
            'affected_files_or_services': remediation.affected_files_or_services,
            'current_observed_state': remediation.current_observed_state,
            'proposed_state': remediation.proposed_state,
            'proposed_changes': [c.model_dump(mode='json') for c in remediation.proposed_changes],
            'proposed_patch': remediation.proposed_patch,
            'justification': remediation.justification,
            'minimal_remediation_rationale': remediation.minimal_remediation_rationale,
            'alternative_options': remediation.alternative_options,
            'execution_allowed': False,
        },
        risk_assessment=risk.model_dump(mode='json'),
        validation_plan=validation_summary or ['Verify service health and error rates return to baseline.'],
        validation_details=validation.model_dump(mode='json'),
        rollback_plan=rollback_summary or ['Restore previous configuration snapshot.'],
        rollback_details=rollback.model_dump(mode='json'),
        execution_status='NOT_EXECUTED',
        approval=approval or ApprovalDecisionRecord(status='PENDING'),
        approval_history=approval_history or [],
    )
    validate_approval_package_schema(pkg.model_dump(mode='json'))
    return pkg
