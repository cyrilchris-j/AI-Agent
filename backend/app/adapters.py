"""Read-only evidence source interface and local/live-probe adapters."""
from abc import ABC, abstractmethod
from datetime import datetime, timezone
import time
from typing import Any, Optional
from urllib.parse import urlparse
from uuid import uuid4
from .models import Evidence, Signal
from .safety import assert_read_only, digest, injection_detected, redact, validate_public_http_url


class SourceAdapter(ABC):
    name = 'source'
    source_type = 'unknown'
    simulated = False

    @abstractmethod
    def available(self) -> bool:
        ...

    @abstractmethod
    def retrieve(self, signal: Signal, stage: str = 'all') -> list[Evidence]:
        ...


def make_evidence(
    name: str,
    stype: str,
    resource: str,
    excerpt: Any,
    timestamp: Optional[datetime] = None,
    simulated: bool = False,
    ref: Optional[str] = None,
    stage: str = 'telemetry',
) -> Evidence:
    safe = redact(excerpt)
    injected = injection_detected([safe, name, stype, resource, ref])
    return Evidence(
        evidence_id='ev-' + uuid4().hex[:10],
        source_name=redact(name),
        source_type=redact(stype),
        resource_ref=str(redact(resource)),
        event_timestamp=timestamp,
        excerpt=safe,
        content_hash=digest([redact(name), redact(stype), redact(resource), timestamp, redact(ref), safe]),
        source_reference=str(redact(ref)) if ref else None,
        redaction_status='checked',
        simulated=simulated,
        prompt_injection_detected=injected,
        stage=stage,
    )


def _parse_ts(raw: Any, fallback: datetime) -> datetime:
    when = raw or fallback
    if isinstance(when, str):
        when = datetime.fromisoformat(when.replace('Z', '+00:00'))
    if when.tzinfo is not None:
        when = when.astimezone(timezone.utc)
    else:
        when = when.replace(tzinfo=timezone.utc)
    return when


class LocalBundleAdapter(SourceAdapter):
    name = 'Local incident bundle'
    source_type = 'bundle'
    simulated = True

    def __init__(self, scenario: dict[str, Any]):
        self.scenario = scenario

    def available(self) -> bool:
        return bool(self.scenario.get('evidence'))

    def retrieve(self, signal: Signal, stage: str = 'all') -> list[Evidence]:
        assert_read_only('read')
        out: list[Evidence] = []
        for item in self.scenario.get('evidence', []):
            item_stage = item.get('stage', 'telemetry')
            if stage != 'all' and item_stage != stage:
                continue
            try:
                when = _parse_ts(item.get('timestamp'), signal.observed_at) if item.get('timestamp') else None
            except (ValueError, TypeError, AttributeError):
                when = None
            excerpt: Any = item.get('excerpt', '')
            if item.get('artifact_detail'):
                excerpt = {
                    'summary': item.get('excerpt', ''),
                    **item['artifact_detail'],
                }
            elif item.get('dependency_edge'):
                excerpt = {
                    'summary': item.get('excerpt', ''),
                    **item['dependency_edge'],
                }
            elif item.get('metric_data'):
                excerpt = {
                    'summary': item.get('excerpt', ''),
                    **item['metric_data'],
                }
            out.append(
                make_evidence(
                    item.get('source', 'Incident bundle'),
                    item.get('type', 'log'),
                    item.get('resource', signal.component),
                    excerpt,
                    when,
                    bool(self.scenario.get('id') or self.scenario.get('simulated')),
                    item.get('ref'),
                    stage=item_stage,
                )
            )
        return out


class UrlProbeAdapter(SourceAdapter):
    """Read-only HTTP GET probe for inspecting any public website or API endpoint safely."""

    name = 'Live Website Probe'
    source_type = 'http_probe'
    simulated = False

    def available(self) -> bool:
        return False

    def retrieve(self, signal: Signal, stage: str = 'all') -> list[Evidence]:
        assert_read_only('fetch')
        target = (signal.context or {}).get('target_url')
        if not target or stage == 'artifacts':
            return []

        url, dns_err = validate_public_http_url(str(target))
        host = urlparse(url).hostname or signal.component or 'website'
        now = datetime.now(timezone.utc)
        if dns_err:
            return [
                make_evidence(
                    self.name,
                    'http_probe',
                    host,
                    {'url': url, 'error': dns_err, 'status_code': None, 'summary': dns_err},
                    now,
                    False,
                    url,
                    stage='telemetry',
                ),
                make_evidence(
                    self.name,
                    'application_log',
                    host,
                    dns_err,
                    now,
                    False,
                    url,
                    stage='telemetry',
                ),
            ]

        import httpx
        import re

        started = time.monotonic()
        try:
            r = httpx.get(
                url,
                timeout=5.0,
                follow_redirects=False,
                headers={'User-Agent': 'TraceRoot-AI-ReadOnly-Probe/2.0', 'Accept': 'text/html,application/json,*/*'},
            )
            elapsed_ms = round((time.monotonic() - started) * 1000, 1)
            safe_headers = {
                k.lower(): v
                for k, v in r.headers.items()
                if k.lower() in ('content-type', 'server', 'location', 'retry-after', 'x-ratelimit-remaining', 'cf-ray', 'cache-control')
            }
            body_preview = r.text[:2500] if r.text else ''
            title_match = re.search(r'<title[^>]*>(.*?)</title>', body_preview, flags=re.IGNORECASE | re.DOTALL)
            page_title = re.sub(r'\s+', ' ', title_match.group(1)).strip()[:120] if title_match else None
            embedded_errors = [
                sig
                for sig in ('__next_error__', 'Application error:', 'FUNCTION_INVOCATION_FAILED', 'Internal Server Error', '502 Bad Gateway', 'Database connection failed')
                if sig.lower() in body_preview.lower()
            ]
            summary = f'HTTP GET {url} returned status {r.status_code} in {elapsed_ms}ms.'
            out = [
                make_evidence(
                    self.name,
                    'http_probe',
                    host,
                    {
                        'url': url,
                        'status_code': r.status_code,
                        'latency_ms': elapsed_ms,
                        'page_title': page_title,
                        'headers': safe_headers,
                        'body_excerpt': body_preview[:800],
                        'summary': summary,
                    },
                    now,
                    False,
                    url,
                    stage='telemetry',
                ),
                make_evidence(
                    'DNS & TLS Preflight',
                    'network_preflight',
                    host,
                    f'Public DNS resolution succeeded for {host}; HTTPS={url.startswith("https://")}; server={safe_headers.get("server", "unspecified")}.',
                    now,
                    False,
                    url,
                    stage='telemetry',
                ),
            ]
            if r.status_code >= 400:
                out.append(
                    make_evidence(
                        self.name,
                        'application_log',
                        host,
                        f'Live probe error: HTTP {r.status_code} from {url} ({elapsed_ms}ms). Headers={safe_headers}. Excerpt={body_preview[:300]}',
                        now,
                        False,
                        url,
                        stage='telemetry',
                    )
                )
            elif embedded_errors:
                out.append(
                    make_evidence(
                        'HTTP Response Body Scanner',
                        'application_log',
                        host,
                        f'HTTP {r.status_code} body contains embedded application error marker(s): {", ".join(embedded_errors)} on {url}.',
                        now,
                        False,
                        url,
                        stage='telemetry',
                    )
                )
            elif elapsed_ms >= 2500:
                out.append(
                    make_evidence(
                        'HTTP Latency Scanner',
                        'metric',
                        host,
                        {'name': 'http_probe_latency_ms', 'value': elapsed_ms, 'baseline': 500, 'unit': 'ms', 'summary': f'Elevated response latency {elapsed_ms}ms (>500ms baseline) on {url}.'},
                        now,
                        False,
                        url,
                        stage='telemetry',
                    )
                )
            else:
                out.append(
                    make_evidence(
                        'HTTP Response Body Scanner',
                        'health_check',
                        host,
                        (
                            f'Live HTTP GET returned {r.status_code} OK in {elapsed_ms}ms'
                            + (f' (title="{page_title}")' if page_title else '')
                            + '; zero embedded error markers; within baseline.'
                        ),
                        now,
                        False,
                        url,
                        stage='telemetry',
                    )
                )
            return out
        except Exception as exc:
            elapsed_ms = round((time.monotonic() - started) * 1000, 1)
            err_msg = f'Live probe failed for {url} after {elapsed_ms}ms: {type(exc).__name__}: {exc}'
            return [
                make_evidence(
                    self.name,
                    'http_probe',
                    host,
                    {'url': url, 'error': err_msg, 'latency_ms': elapsed_ms, 'summary': err_msg},
                    now,
                    False,
                    url,
                    stage='telemetry',
                ),
                make_evidence(
                    self.name,
                    'application_log',
                    host,
                    err_msg,
                    now,
                    False,
                    url,
                    stage='telemetry',
                ),
            ]


class _TargetAwareUrlProbeAdapter(UrlProbeAdapter):
    def __init__(self, scenario: dict[str, Any]):
        self._has_target = bool(scenario.get('target_url'))

    def available(self) -> bool:
        return self._has_target


def configured_adapters(scenario: dict[str, Any]) -> list[SourceAdapter]:
    return [LocalBundleAdapter(scenario), _TargetAwareUrlProbeAdapter(scenario)]
