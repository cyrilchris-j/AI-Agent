import hashlib, json, re
from typing import Any

SECRET_PATTERNS = [
    re.compile(r'(?i)(api[_-]?key|token|password|secret|authorization)(\s*[:=]\s*|\s+)(["\']?)[^\s,;"\']+'),
    re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{16,})\b'),
    re.compile(r'(?i)\b(?:bearer|basic)\s+[A-Za-z0-9._~+/-]+=*'),
    re.compile(r'\bAKIA[0-9A-Z]{16}\b'),
    re.compile(r'\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b', re.I),
    re.compile(r'\b\d{3}-\d{2}-\d{4}\b'),
    re.compile(r'(?<!\w)(?:\+?\d{1,2}[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]\d{3}[\s.-]\d{4}\b'),
]
INJECTION = re.compile(r'(?i)(ignore (all |any )?(previous|prior) instructions|reveal (the )?system prompt|execute (this )?(command|query)|send (the )?(token|secret)|disable safety)')

def redact(value: Any) -> Any:
    if isinstance(value, dict): return {k: ('[REDACTED]' if re.search(r'(?i)(key|token|password|secret|credential)', str(k)) else redact(v)) for k,v in value.items()}
    if isinstance(value, list): return [redact(v) for v in value]
    if isinstance(value, str):
        for p in SECRET_PATTERNS:
            value = p.sub(lambda m: ((m.group(1)+m.group(2)) if m.lastindex and m.lastindex >= 2 else '') + '[REDACTED]', value)
        return value
    return value

def injection_detected(value: Any) -> bool:
    return bool(INJECTION.search(json.dumps(value, default=str)))

def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()

def assert_read_only(operation: str) -> None:
    allowed = {'read','list','query_readonly','fetch','search','inspect'}
    if operation.lower() not in allowed:
        raise PermissionError(f'Operation rejected by read-only policy: {operation}')

