import hashlib
import hmac
import ipaddress
import json
import os
import re
import socket
from functools import lru_cache
from jsonschema import Draft202012Validator
from . import ROOT
from typing import Any, Optional
from urllib.parse import urlparse

SECRET_PATTERNS = [
    re.compile(r'(?i)\b(?:bearer|basic|apitoken)\s+[A-Za-z0-9._~+/-]+=*'),
    re.compile(r'\bgsk_[A-Za-z0-9_-]{12,}\b'),
    re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----'),
    re.compile(r'''(?i)["'](?:api[_-]?key|[\w-]*token|password|passwd|secret|authorization|cookie|private[_-]?key|email|phone|full_name)["']\s*:\s*["'][^"']+["']'''),
    re.compile(r'(?<!\d)(?:\+91[ -]?)?[6-9]\d{9}(?!\d)'),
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
            k = redact(str(k))
            if re.search(r'(?i)(api[_-]?key|token|password|passwd|secret|credential|authorization|cookie|email|phone|full_name|address|private[_-]?key)', str(k)):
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
        return {k: strip_answer_keys(v) for k, v in value.items() if str(k).lower() not in ANSWER_KEY_FIELDS and not str(k).lower().startswith('expected_') and str(k).lower() not in {'root_cause', 'solution', 'diagnosis', 'answer'}}
    if isinstance(value, list):
        return [strip_answer_keys(v) for v in value]
    return value


def validate_readonly_query(query: str) -> str:
    q = (query or '').strip()
    if not q or len(q) > 300 or not SAFE_PROMQL_RE.match(q):
        raise ValueError('Query rejected by read-only telemetry query allowlist.')
    return q


def _is_restricted_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    # Handle DNS64/NAT64 well-known prefix (64:ff9b::/96) by validating the embedded IPv4 target
    if isinstance(ip, ipaddress.IPv6Address) and int(ip) >> 32 == 0x0064FF9B0000000000000000:
        ip = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or not ip.is_global
    )


def validate_public_http_url(raw_url: str) -> tuple[str, Optional[str]]:
    """Validate URL for read-only probing and block SSRF targets (localhost, metadata, private IPs).

    Returns (normalized_url, dns_error_or_none). Raises ValueError/PermissionError if unsafe.
    """
    url = (raw_url or '').strip()
    if not url:
        raise ValueError('Target URL cannot be empty.')
    parsed = urlparse(url)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc or not parsed.hostname:
        raise ValueError('Target URL must be a valid http:// or https:// address.')
    if parsed.username or parsed.password:
        raise ValueError('Credentials inside target URL are not permitted.')

    host = parsed.hostname.lower().strip('.')
    if host in ('localhost', 'metadata.google.internal') or host.endswith(('.local', '.internal', '.localhost')):
        raise PermissionError(f'Restricted host "{host}" blocked by SSRF safety policy.')

    try:
        ipaddress.ip_address(host)
        if _is_restricted_ip(host):
            raise PermissionError(f'Private/loopback IP "{host}" blocked by SSRF safety policy.')
        return url, None
    except ValueError:
        pass

    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == 'https' else 80), type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        return url, f'DNS resolution failed for {host}: {exc}'

    for info in infos:
        addr = info[4][0]
        if _is_restricted_ip(addr):
            raise PermissionError(f'Host "{host}" resolved to restricted address "{addr}" and was blocked by SSRF policy.')
    return url, None


@lru_cache(maxsize=2)
def schema_validator(name):
    schema = json.loads((ROOT / 'schemas' / (name + '.schema.json')).read_text())
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def validate_document(name, value):
    error = next(schema_validator(name).iter_errors(value), None)
    if error:
        raise ValueError(f'Invalid {name} at {error.json_path} ({error.validator})')


def validate_approval_package_schema(pkg: dict[str, Any]) -> None:
    if pkg.get('package_version') == '2.1.0':
        validate_document('approval-package', pkg)
        ids = {ev['evidence_id'] for ev in pkg['evidence']}
        for claim in [pkg, *pkg['hypotheses'], *pkg['investigation_trace']]:
            for key in ('supporting_evidence_ids', 'contradicting_evidence_ids', 'evidence_ids'):
                if set(claim.get(key, [])) - ids:
                    raise ValueError('Unknown evidence reference in package')
        if pkg['outcome'] == 'incident' and not pkg['supporting_evidence_ids']:
            raise ValueError('An incident requires supporting evidence')
        return
    # Preserve access to historical packages stored before schema 2.1.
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
