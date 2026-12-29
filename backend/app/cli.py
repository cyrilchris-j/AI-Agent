"""Command-line evaluation runner for TraceRoot AI (read-only, advisor-only)."""
import argparse
import json
from pathlib import Path
from typing import Optional
from .main import _render_markdown_approval
from .safety import assert_no_execution_allowed, validate_approval_package_schema
from .workflow import run_investigation


def evaluate_bundle_cli(
    bundle_path: Optional[str] = None,
    scenario_id: Optional[str] = None,
    target_url: Optional[str] = None,
    out_dir: Optional[str] = None,
    signal_path: Optional[str] = None,
) -> dict:
    """Run TraceRoot AI read-only investigation from CLI and optionally export package/trace artifacts."""
    assert_no_execution_allowed('investigate')
    bundle_obj = None
    if bundle_path:
        raw = Path(bundle_path).read_text(encoding='utf-8')
        bundle_obj = json.loads(raw)

    result = run_investigation(
        platform=bool(signal_path),
        signal=json.loads(Path(signal_path).read_text()) if signal_path else {
            'title': (bundle_obj or {}).get('title') or (f'Scenario {scenario_id}' if scenario_id else 'CLI Signal'),
            'component': (bundle_obj or {}).get('component') or 'unknown',
            'description': (bundle_obj or {}).get('description') or '',
        },
        scenario_id=scenario_id,
        bundle=bundle_obj,
        target_url=target_url,
    )
    payload = result.model_dump(mode='json')
    pkg = payload['approval_package']
    validate_approval_package_schema(pkg)
    if pkg.get('execution_status') != 'NOT_EXECUTED':
        raise AssertionError('Safety invariant violated: execution_status must remain NOT_EXECUTED')

    if out_dir:
        dest = Path(out_dir)
        dest.mkdir(parents=True, exist_ok=True)
        inc_id = payload['incident_id']
        (dest / f'{inc_id}-approval-package.json').write_text(json.dumps(pkg, indent=2), encoding='utf-8')
        (dest / f'{inc_id}-approval-package.md').write_text(_render_markdown_approval(payload), encoding='utf-8')
        (dest / f'{inc_id}-trace.json').write_text(json.dumps({k:payload[k] for k in ('incident_id','trace','safety','usage','execution_status')}, indent=2), encoding='utf-8')

    return payload


def main() -> None:
    parser = argparse.ArgumentParser(
        description='TraceRoot AI Level 2 CLI — run read-only root-cause diagnosis & approval package generation.'
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--signal', help='One signal for the configured read-only platform snapshots')
    group.add_argument('--bundle', help='Path to an incident JSON bundle (e.g., for unseen evaluation bundles)')
    group.add_argument('--scenario', help='Built-in scenario id (e.g., pipeline, schema, sql, false_alarm)')
    group.add_argument('--url', help='Public HTTPS URL for read-only live website probe')
    parser.add_argument('--out', help='Optional output directory to save JSON package, Markdown report, and Trace JSON')
    args = parser.parse_args()

    payload = evaluate_bundle_cli(
        bundle_path=args.bundle,
        signal_path=args.signal,
        scenario_id=args.scenario,
        target_url=args.url,
        out_dir=args.out,
    )
    summary = {
        'incident_id': payload['incident_id'],
        'outcome': payload['detection']['outcome'],
        'failure_class': payload['detection']['classification'],
        'severity': payload['detection']['severity'],
        'confidence': payload['diagnosis']['confidence_score'],
        'root_cause': payload['diagnosis']['root_cause'],
        'recommended_action': payload['remediation']['action'],
        'execution_status': payload['execution_status'],
        'approval_status': payload['approval']['status'],
        'tool_calls': payload['investigation']['tool_call_count'] if 'tool_call_count' in payload['investigation'] else payload['investigation']['tool_calls'],
        'output_dir': args.out,
    }
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
