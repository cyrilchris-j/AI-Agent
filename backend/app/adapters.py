"""Read-only evidence source interface and independently configured adapters."""
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import uuid4
import os
from .models import Evidence, Signal
from .safety import redact, digest, injection_detected, assert_read_only, validate_readonly_query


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
    injected = injection_detected(safe)
    return Evidence(
        evidence_id='ev-' + uuid4().hex[:10],
        source_name=name,
        source_type=stype,
        resource_ref=str(redact(resource)),
        event_timestamp=timestamp,
        excerpt=safe,
        content_hash=digest(safe),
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
            when = _parse_ts(item.get('timestamp'), signal.observed_at)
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
                    bool(self.scenario.get('id')),
                    item.get('ref'),
                    stage=item_stage,
                )
            )
        return out


class GitHubAdapter(SourceAdapter):
    name = 'GitHub'
    source_type = 'github'

    def available(self) -> bool:
        return bool(os.getenv('GITHUB_TOKEN') and os.getenv('GITHUB_REPOSITORY'))

    def retrieve(self, signal: Signal, stage: str = 'all') -> list[Evidence]:
        assert_read_only('read')
        if not os.getenv('GITHUB_TOKEN'):
            raise RuntimeError('GITHUB_TOKEN/repository configuration unavailable')
        repo = os.getenv('GITHUB_REPOSITORY')
        if not repo:
            raise RuntimeError('GITHUB_REPOSITORY is not configured')
        import httpx

        r = httpx.get(
            f'https://api.github.com/repos/{repo}/commits',
            headers={
                'Authorization': f"Bearer {os.getenv('GITHUB_TOKEN')}",
                'Accept': 'application/vnd.github+json',
            },
            params={'per_page': 5},
            timeout=8,
        )
        r.raise_for_status()
        return [
            make_evidence(
                self.name,
                'git_history',
                repo,
                {'sha': x['sha'], 'message': x['commit']['message']},
                datetime.fromisoformat(x['commit']['author']['date'].replace('Z', '+00:00')),
                False,
                x['html_url'],
                stage='artifacts',
            )
            for x in r.json()
        ]


class GoogleCloudAdapter(SourceAdapter):
    name = 'Google Cloud'
    source_type = 'gcp'

    def available(self) -> bool:
        return bool(os.getenv('GCP_PROJECT_ID') and os.getenv('GOOGLE_APPLICATION_CREDENTIALS'))

    def retrieve(self, signal: Signal, stage: str = 'all') -> list[Evidence]:
        assert_read_only('read')
        if not self.available():
            raise RuntimeError('GCP project or credentials unavailable')
        from google.cloud import logging as cloud_logging

        client = cloud_logging.Client(project=os.getenv('GCP_PROJECT_ID'))
        entries = list(
            client.list_entries(
                filter_=f'resource.labels.project_id="{os.getenv("GCP_PROJECT_ID")}"',
                max_results=30,
            )
        )
        return [
            make_evidence(
                self.name,
                'cloud_log',
                str(e.resource),
                {'payload': e.payload, 'severity': e.severity},
                e.timestamp,
                False,
                stage='telemetry',
            )
            for e in entries
        ]


class InstanaAdapter(SourceAdapter):
    name = 'IBM Instana'
    source_type = 'instana'

    def available(self) -> bool:
        return bool(os.getenv('INSTANA_BASE_URL') and os.getenv('INSTANA_API_TOKEN'))

    def retrieve(self, signal: Signal, stage: str = 'all') -> list[Evidence]:
        assert_read_only('read')
        if not self.available():
            raise RuntimeError('Instana URL or token unavailable')
        import httpx

        url = os.getenv('INSTANA_BASE_URL', '').rstrip('/') + '/api/application-monitoring/services'
        r = httpx.get(
            url,
            headers={
                'Authorization': f"apiToken {os.getenv('INSTANA_API_TOKEN')}",
                'Accept': 'application/json',
            },
            timeout=8,
        )
        r.raise_for_status()
        return [
            make_evidence(
                self.name,
                'service_map',
                'services',
                r.json(),
                None,
                False,
                url,
                stage='artifacts',
            )
        ]


class PrometheusAdapter(SourceAdapter):
    name = 'Prometheus'
    source_type = 'prometheus'

    def available(self) -> bool:
        return bool(os.getenv('PROMETHEUS_URL'))

    def retrieve(self, signal: Signal, stage: str = 'all') -> list[Evidence]:
        assert_read_only('query_readonly')
        base = os.getenv('PROMETHEUS_URL', '').rstrip('/')
        if not base:
            raise RuntimeError('PROMETHEUS_URL is not configured')
        import httpx

        safe_comp = ''.join(ch for ch in (signal.component or 'unknown') if ch.isalnum() or ch in '-_')
        promql = validate_readonly_query(f'up{{job="{safe_comp}"}}')
        url = f'{base}/api/v1/query'
        r = httpx.get(url, params={'query': promql}, timeout=8)
        r.raise_for_status()
        return [
            make_evidence(
                self.name,
                'metric',
                safe_comp,
                r.json(),
                None,
                False,
                url,
                stage='telemetry',
            )
        ]


def external_adapters() -> list[SourceAdapter]:
    return [GitHubAdapter(), GoogleCloudAdapter(), InstanaAdapter(), PrometheusAdapter()]


def configured_adapters(scenario: dict[str, Any]) -> list[SourceAdapter]:
    return [LocalBundleAdapter(scenario), *external_adapters()]
