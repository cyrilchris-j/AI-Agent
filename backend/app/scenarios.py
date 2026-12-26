"""Synthetic incident bundle catalog kept strictly separate from the investigation agent."""
import json
from pathlib import Path
from typing import Any
from .safety import strip_answer_keys

_CANDIDATE_DIRS = [
    Path(__file__).resolve().parent.parent.parent / 'incident-bundles',
    Path(__file__).resolve().parent.parent / 'incident-bundles',
    Path('/app/incident-bundles'),
]


def _resolve_bundle_dir() -> Path:
    for p in _CANDIDATE_DIRS:
        if p.is_dir():
            return p
    return _CANDIDATE_DIRS[0]


SCENARIO_CATALOG = [
    ('pipeline', 'pipeline-failure.json', 'data_pipeline', 'Scheduled pipeline execution failed'),
    ('schema', 'schema-mismatch.json', 'schema_contract', 'Incoming schema differs from the published contract'),
    ('sql', 'sql-error.json', 'sql_transformation', 'Transformation query failed during execution'),
    ('gcp', 'service-degradation.json', 'gcp_service', 'Cloud service availability signal degraded'),
    ('auth', 'auth-failure.json', 'auth_connectivity', 'Connection attempts are being rejected'),
    ('infra', 'infra-config.json', 'infrastructure_config', 'Runtime behavior changed after configuration update'),
    ('api', 'api-ratelimit.json', 'api_dependency', 'Upstream API requests are failing or throttled'),
    ('quality', 'data-quality.json', 'data_quality', 'Incoming records violate expected quality checks'),
    ('code', 'app-code-defect.json', 'application_code', 'Application behavior regressed after code change'),
    ('false_alarm', 'false-alarm.json', 'unknown', 'Metric alert triggered without corroborating service degradation'),
    ('uncertain', 'insufficient-evidence.json', 'unknown', 'Anomaly observed but available evidence is insufficient'),
    ('conflicting', 'conflicting-evidence.json', 'unknown', 'Conflicting worker error and healthy probe telemetry'),
]


def bundle_to_evidence_records(bundle: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert raw telemetry sections of a bundle into normalized read-only records (no labels)."""
    records: list[dict[str, Any]] = []
    comp = bundle.get('component') or bundle.get('service') or 'unknown'
    obs = bundle.get('observed_at')

    for item in bundle.get('logs', []):
        records.append({
            'source': item.get('source', 'logs'),
            'type': item.get('type', 'application_log'),
            'resource': item.get('resource', comp),
            'excerpt': item.get('excerpt') or item.get('message', ''),
            'timestamp': item.get('timestamp', obs),
            'ref': item.get('ref'),
            'stage': 'telemetry',
        })

    for item in bundle.get('metrics', []):
        excerpt = item.get('summary') or (
            f"Metric {item.get('name', 'metric')}={item.get('value')} {item.get('unit', '')} "
            f"(baseline {item.get('baseline')})"
        ).strip()
        records.append({
            'source': 'metrics',
            'type': 'metric',
            'resource': item.get('resource', comp),
            'excerpt': excerpt,
            'timestamp': item.get('timestamp', obs),
            'stage': 'telemetry',
            'metric_data': {
                'name': item.get('name'),
                'value': item.get('value'),
                'baseline': item.get('baseline'),
                'unit': item.get('unit'),
            },
        })

    for item in bundle.get('events', []):
        typ = item.get('type', 'event')
        stage = 'artifacts' if typ in ('change_history', 'git_history', 'configuration_snapshot', 'schema_snapshot') else 'telemetry'
        records.append({
            'source': item.get('source', 'events'),
            'type': typ,
            'resource': item.get('resource', comp),
            'excerpt': item.get('excerpt') or item.get('message', ''),
            'timestamp': item.get('timestamp', obs),
            'ref': item.get('ref'),
            'stage': stage,
        })

    for dep in bundle.get('dependencies', []):
        records.append({
            'source': 'dependency',
            'type': 'service_map',
            'resource': dep.get('source', comp),
            'excerpt': dep.get('evidence') or f"{dep.get('source')} -> {dep.get('target')} ({dep.get('relationship', 'dependency')})",
            'timestamp': dep.get('timestamp', obs),
            'stage': 'artifacts',
            'dependency_edge': {
                'source': dep.get('source', comp),
                'target': dep.get('target', comp),
                'relationship': dep.get('relationship', 'dependency'),
            },
        })

    for art in bundle.get('artifacts', []):
        records.append({
            'source': 'repository_artifact',
            'type': art.get('artifact_type', 'configuration_snapshot'),
            'resource': art.get('resource', comp),
            'excerpt': art.get('summary', ''),
            'timestamp': art.get('timestamp', obs),
            'ref': art.get('path'),
            'stage': 'artifacts',
            'artifact_detail': {
                'path': art.get('path'),
                'artifact_type': art.get('artifact_type'),
                'current_snippet': art.get('current_snippet'),
                'previous_snippet': art.get('previous_snippet'),
                'commit_sha': art.get('commit_sha'),
            },
        })

    return records


def _load_scenarios() -> dict[str, dict[str, Any]]:
    bdir = _resolve_bundle_dir()
    loaded: dict[str, dict[str, Any]] = {}
    for sid, filename, catalog_domain, catalog_title in SCENARIO_CATALOG:
        path = bdir / filename
        raw_bundle = json.loads(path.read_text(encoding='utf-8'))
        sanitized_bundle = strip_answer_keys(raw_bundle)
        loaded[sid] = {
            'id': sid,
            'catalog_title': catalog_title,
            'catalog_domain': catalog_domain,
            'bundle_file': filename,
            'title': sanitized_bundle['title'],
            'component': sanitized_bundle['component'],
            'observed_at': sanitized_bundle['observed_at'],
            'description': sanitized_bundle.get('description') or sanitized_bundle['title'],
            'bundle': sanitized_bundle,
            'evidence': bundle_to_evidence_records(sanitized_bundle),
        }
    return loaded


SCENARIOS = _load_scenarios()


def get_agent_bundle_for_scenario(scenario_id: str) -> dict[str, Any]:
    """Return ONLY telemetry-bearing bundle data to the agent; never pass expected answers."""
    if scenario_id not in SCENARIOS:
        raise ValueError(f'Unknown scenario: {scenario_id}')
    sc = SCENARIOS[scenario_id]
    return {
        'id': scenario_id,
        'title': sc['title'],
        'component': sc['component'],
        'observed_at': sc['observed_at'],
        'description': sc['description'],
        'bundle': strip_answer_keys(sc['bundle']),
        'evidence': sc['evidence'],
    }


def list_scenarios() -> list[dict[str, Any]]:
    return [
        {
            'id': k,
            'title': v['title'],
            'catalog_title': v['catalog_title'],
            'failure_domain': v['catalog_domain'],
            'component': v['component'],
            'bundle_file': v['bundle_file'],
            'environment': v['bundle'].get('environment', 'staging'),
            'alerts_count': len(v['bundle'].get('alerts', [])),
            'metrics_count': len(v['bundle'].get('metrics', [])),
            'logs_count': len(v['bundle'].get('logs', [])),
            'events_count': len(v['bundle'].get('events', [])),
            'artifacts_count': len(v['bundle'].get('artifacts', [])),
            'data_mode': 'demo',
        }
        for k, v in SCENARIOS.items()
    ]
