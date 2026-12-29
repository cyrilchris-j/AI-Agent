"""Fixed read-only tool surface. The caller never supplies a filename or query."""
from collections import defaultdict, deque
from datetime import timedelta
import json
import os
from pathlib import Path

from . import ROOT
from .adapters import LocalBundleAdapter, _parse_ts
from .safety import assert_read_only, strip_answer_keys
from .scenarios import bundle_to_evidence_records

FILES = {
    'inspect_logs': 'logs',
    'query_alerts_and_metrics': 'metrics',
    'inspect_dependencies': 'dependencies',
    'inspect_execution_history': 'events',
    'inspect_configs_and_code': 'artifacts',
}


def reachable(start, edges, reverse=False):
    graph = defaultdict(list)
    for edge in edges:
        a, b = edge['source'], edge['target']
        graph[b if reverse else a].append(a if reverse else b)
    queue = deque([start])
    seen = {start}
    found = []
    while queue:
        for node in graph[queue.popleft()]:
            if node not in seen:
                seen.add(node)
                found.append(node)
                queue.append(node)
    return found


def read_platform(tool, signal, prior):
    assert_read_only('read')
    section = FILES[tool]
    root = Path(os.getenv('PLATFORM_DIR') or ROOT / 'platform').resolve()
    path = root / (section + '.json')
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 4_000_000:
        raise ValueError(f'{section} snapshot unavailable or exceeds size limit')
    with path.open('r', encoding='utf8') as stream:
        items = strip_answer_keys(json.load(stream))
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise ValueError(f'Invalid {section} snapshot')
    start = signal.observed_at - timedelta(hours=1)
    items = [x for x in items if start <= _parse_ts(x.get('timestamp'), signal.observed_at) <= signal.observed_at]
    edges = [x['excerpt'] for x in prior if x['source_type'] == 'service_map']
    if section == 'dependencies':
        edges = [x for x in items if isinstance(x.get('source'), str) and isinstance(x.get('target'), str)]
    scope = {signal.component, *reachable(signal.component, edges, reverse=True)}
    if section == 'dependencies':
        items = [x for x in edges if x['source'] in scope]
    else:
        items = [x for x in items if x.get('resource') in scope]
    records = bundle_to_evidence_records({'component': signal.component, section: items})
    return LocalBundleAdapter({'evidence': records, 'simulated': True}).retrieve(signal), sorted(scope)
