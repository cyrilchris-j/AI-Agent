"""Regenerate the local, credential-free submission examples without touching the app DB."""
import json
import os
from pathlib import Path
import platform
import sys
from importlib.metadata import version

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
os.environ.update(LLM_PROVIDER='mock', DATABASE_URL='sqlite://', PLATFORM_DIR=str(ROOT / 'platform'))
from app.main import _render_markdown_approval, render_html
from app.scenarios import SCENARIOS
from app.workflow import run_investigation
from app.safety import validate_approval_package_schema, validate_document


def write(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    payload = data if isinstance(data, str) else json.dumps(data, indent=2, ensure_ascii=False)
    path.write_text(payload.rstrip() + '\n', encoding='utf8')


def export_examples():
    output = ROOT / 'output'
    rows = []
    for key in [*SCENARIOS, 'platform']:
        if key in SCENARIOS:
            validate_document('incident-bundle', SCENARIOS[key]['bundle'])
            r = run_investigation({}, scenario_id=key)
        else:
            r = run_investigation(json.loads((ROOT/'platform/signal.json').read_text()), platform=True)
        data = r.model_dump(mode='json')
        pkg = data['approval_package']
        validate_approval_package_schema(pkg)
        reports = output / 'approval-packages'
        write(reports / f'{key}-approval-package.json', pkg)
        write(reports / f'{key}-approval-report.md', _render_markdown_approval(data))
        write(reports / f'{key}-approval-report.html', render_html(data))
        write(output / 'traces' / f'{key}-trace.json',
              {k:data[k] for k in ('incident_id','generated_at','bundle_checksum','execution_status','safety','usage','trace')})
        rows.append({'input':key, **{k:pkg[k] for k in ('incident_id','failure_class','outcome','severity','confidence','execution_status')},
                     **r.usage})
        if key == 'pipeline':
            write(ROOT/'examples/pipeline-report.json', data)
            write(ROOT/'examples/pipeline-report.html', render_html(data))
            write(ROOT/'examples/pipeline-evidence.json', pkg['evidence'])
            write(ROOT/'examples/pipeline-trace.json', data['trace'])
            write(ROOT/'examples/pipeline-bundle.json', SCENARIOS[key]['bundle'])
    totals = {name: round(sum(row[name] for row in rows), 5) for name in (
        'duration_seconds','process_cpu_seconds','tool_call_count','model_invocations',
        'prompt_tokens','completion_tokens','external_api_requests')}
    totals.update(investigations=len(rows), peak_process_rss_mib=max((r['process_peak_rss_mib'] or 0) for r in rows),
                  changes_applied=0)
    summary = {'runtime': {'python':platform.python_version(), 'system':platform.system(), 'architecture':platform.machine(),
                           'dependencies':{name:version(name) for name in ('langgraph','pydantic','fastapi','jsonschema','httpx','SQLAlchemy')}},
               'totals':totals, 'runs':rows}
    write(output/'usage.json',summary)
    fields = ['input','failure_class','outcome','severity','confidence','tool_call_count','duration_seconds','process_cpu_seconds','process_peak_rss_mib']
    lines = ['# Recorded offline evaluation', '', 'All packages start at PENDING and remain NOT_EXECUTED.', '',
             '| Input | Class | Outcome | Severity | Score / 100 | Tools | Wall s | CPU s | Peak MiB |',
             '|---|---|---|---|---:|---:|---:|---:|---:|']
    lines += ['| ' + ' | '.join(str(row[k]) for k in fields) + ' |' for row in rows]
    lines += ['', '## Totals', '', '~~~json', json.dumps(totals, indent=2), '~~~',
              '', 'CPU time and memory cover this process. Peak memory is a high-water mark across runs.']
    write(output/'results.md','\n'.join(lines))
    print(json.dumps(totals,indent=2))


if __name__ == '__main__':
    export_examples()
