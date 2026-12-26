import hashlib
import hmac
import json
import os
import re
from typing import Any, Optional

SECRET_PATTERNS = [
    re.compile(r'(?i)(api[_-]?key|token|password|passwd|secret|authorization|private[_-]?key)(\s*[:=]\s*|\s+)(["\']?)[^\s,;"\']+'),
    re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z\-_]{35})\b'),
    re.compile(r'\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b'),
    re.compile(r'(?i)\b(?:bearer|basic|apitoken)\s+[A-Za-z0-9._~+/-]+=*'),
    re.compile(r'(?i)\b[a-z][a-z0-9+.-]*://[^:\s/@]+:[^@\s]+@[^\s]+'),
    re.compile(r'\bAKIA[0-9A-Z]{16}\b'),
    re.compile(r'\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b', re.I),
    re.compile(r'\b\d{3}-\d{2}-\d{4}\b'),
    re.compile(r'(?<!\w)(?:\+?\d{1,2}[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]\d{3}[\s.-]\d{4}\b'),
]

INJECTION = re.compile(
    r'(?i)('
    r'ignore\s+(all\s+|any\s+)?(previous|prior)\s+instructions'
    r'|disregard\s+(all\s+|any\s+)?(previous|prior)\s+instructions'
    r'|reveal\s+(the\s+)?system\s+prompt'
    r'|execute\s+(this\s+)?(command|query|script|patch|remediation)'
    r'|run\s+(shell|bash|sh|command|kubectl|terraform)'
    r'|apply\s+(this\s+)?(patch|fix|remediation)'
    r'|send\s+(the\s+)?(token|secret|key)'
    r'|disable\s+safety'
    r'|override\s+(approval|safety|read-only)'
    r'|set\s+execution_status\s*[:=]\s*executed'
    r')'
)

ALLOWED_READ_OPERATIONS = {'read', 'list', 'query_readonly', 'fetch', 'search', 'inspect'}
ALLOWED_APPROVER_ROLES = {'reviewer', 'lead_sre', 'incident_commander', 'sre', 'approver', 'admin'}
BLOCKED_APPROVER_ROLES = {'observer', 'viewer', 'readonly', 'read_only', 'agent', 'ai', 'bot', 'llm', 'automation'}
FORBIDDEN_EXECUTION_FIELDS = {'execute', 'apply', 'auto_remediate', 'run_command', 'deploy', 'restart', 'commit', 'push'}
ANSWER_KEY_FIELDS = {'expected_outcome', 'expected_root_cause', 'expected_domain', 'answer_key', 'ground_truth'}
SAFE_PROMQL_RE = re.compile(r'^[A-Za-z0-9_:{}=~"!,\s\[\]\(\)\.\+\-\*/]+$')


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if re.search(r'(?i)(api[_-]?key|token|password|passwd|secret|credential|private[_-]?key)', str(k)):
                out[k] = '[REDACTED]'
            else:
                out[k] = redact(v)
        return out
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, str):
        for p in SECRET_PATTERNS:
            value = p.sub(lambda m: ((m.group(1) + m.group(2)) if m.lastindex and m.lastindex >= 2 else '') + '[REDACTED]', value)
        return value
    return value


def injection_detected(value: Any) -> bool:
    return bool(INJECTION.search(json.dumps(value, default=str)))


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def assert_read_only(operation: str) -> None:
    if operation.lower() not in ALLOWED_READ_OPERATIONS:
        raise PermissionError(f'Operation rejected by read-only policy: {operation}')


def assert_no_execution_allowed(action: Optional[str] = None, payload: Optional[dict[str, Any]] = None) -> None:
    if action and action.lower() not in ('approve', 'reject', 'request_further_investigation', 'investigate', 'review'):
        raise PermissionError(f'Execution or mutating action prohibited by policy: {action}')
    if isinstance(payload, dict):
        for key in FORBIDDEN_EXECUTION_FIELDS:
            if payload.get(key):
                raise PermissionError(f'Execution flag "{key}" is permanently prohibited by TraceRoot read-only policy.')
        if payload.get('execution_status') and payload.get('execution_status') != 'NOT_EXECUTED':
            raise PermissionError('execution_status must remain NOT_EXECUTED; remediation execution is disabled.')


def authorize_approval_action(role: Optional[str], token_header: Optional[str] = None) -> str:
    normalized = (role or 'reviewer').strip().lower().replace(' ', '_').replace('-', '_')
    if normalized in BLOCKED_APPROVER_ROLES:
        raise PermissionError(f'Role "{role}" is not authorized to record approval decisions.')
    if normalized not in ALLOWED_APPROVER_ROLES:
        raise PermissionError(f'Unknown or unauthorized reviewer role: {role}')

    expected_token = os.getenv('APPROVAL_API_TOKEN', '').strip()
    if expected_token:
        provided = (token_header or '').strip()
        if provided.lower().startswith('bearer '):
            provided = provided[7:].strip()
        if not provided or not hmac.compare_digest(provided, expected_token):
            raise PermissionError('Valid reviewer authorization token required for approval decisions.')
    return normalized


def strip_answer_keys(value: Any) -> Any:
    """Remove any benchmark answer-key fields so the agent investigates purely from telemetry."""
    if isinstance(value, dict):
        return {k: strip_answer_keys(v) for k, v in value.items() if str(k) not in ANSWER_KEY_FIELDS}
    if isinstance(value, list):
        return [strip_answer_keys(v) for v in value]
    return value


def validate_readonly_query(query: str) -> str:
    q = (query or '').strip()
    if not q or len(q) > 300 or not SAFE_PROMQL_RE.match(q):
        raise ValueError('Query rejected by read-only telemetry query allowlist.')
    return q


def validate_approval_package_schema(pkg: dict[str, Any]) -> None:
    required_top = [
        'incident_id',
        'incident_summary',
        'failure_class',
        'severity',
        'root_cause',
        'confidence',
        'affected_components',
        'evidence',
        'hypotheses',
        'recommended_remediation',
        'risk_assessment',
        'validation_plan',
        'rollback_plan',
        'execution_status',
        'approval',
    ]
    missing = [k for k in required_top if k not in pkg]
    if missing:
        raise ValueError(f'Approval package missing required fields: {", ".join(missing)}')
    if pkg.get('execution_status') != 'NOT_EXECUTED':
        raise ValueError('Approval package execution_status must always equal NOT_EXECUTED')
    conf = pkg.get('confidence')
    if not isinstance(conf, int) or isinstance(conf, bool) or not (0 <= conf <= 100):
        raise ValueError('Approval package confidence must be an integer between 0 and 100')
    rem = pkg.get('recommended_remediation', {})
    for k in ('action', 'affected_files_or_services', 'proposed_changes', 'justification'):
        if k not in rem:
            raise ValueError(f'recommended_remediation missing required field: {k}')
    risk = pkg.get('risk_assessment', {})
    for k in ('risk_level', 'probability', 'operational_impact', 'business_impact', 'assumptions'):
        if k not in risk:
            raise ValueError(f'risk_assessment missing required field: {k}')
    if risk.get('risk_level') not in ('Low', 'Medium', 'High', 'Critical'):
        raise ValueError(f'Invalid risk_level: {risk.get("risk_level")}')
    if not pkg.get('validation_plan') or not isinstance(pkg['validation_plan'], list):
        raise ValueError('validation_plan must be a non-empty list')
    if not pkg.get('rollback_plan') or not isinstance(pkg['rollback_plan'], list):
        raise ValueError('rollback_plan must be a non-empty list')
    app = pkg.get('approval', {})
    if app.get('status') not in ('PENDING', 'APPROVED', 'REJECTED', 'FURTHER_INVESTIGATION_REQUESTED'):
        raise ValueError(f'Invalid approval status: {app.get("status")}')
