"""Read-only evidence source interface and independently configured adapters."""
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import uuid4
import os
from .models import Evidence, Signal
from .safety import redact, digest, injection_detected, assert_read_only

class SourceAdapter(ABC):
    name = 'source'; source_type = 'unknown'; simulated = False
    @abstractmethod
    def available(self) -> bool: ...
    @abstractmethod
    def retrieve(self, signal: Signal) -> list[Evidence]: ...

def make_evidence(name: str, stype: str, resource: str, excerpt: Any, timestamp: Optional[datetime]=None, simulated=False, ref=None) -> Evidence:
    safe = redact(excerpt); injected = injection_detected(safe)
    return Evidence(evidence_id='ev-'+uuid4().hex[:10], source_name=name, source_type=stype,
        resource_ref=str(redact(resource)), event_timestamp=timestamp, excerpt=safe, content_hash=digest(safe),
        source_reference=str(redact(ref)) if ref else None, simulated=simulated, prompt_injection_detected=injected)

class LocalBundleAdapter(SourceAdapter):
    name='Local incident bundle'; source_type='bundle'; simulated=True
    def __init__(self, scenario: dict[str, Any]): self.scenario=scenario
    def available(self): return True
    def retrieve(self, signal):
        assert_read_only('read')
        out=[]
        for item in self.scenario.get('evidence',[]):
            when=item.get('timestamp') or signal.observed_at
            if isinstance(when,str): when=datetime.fromisoformat(when.replace('Z','+00:00'))
            if when.tzinfo is not None: when=when.astimezone(timezone.utc)
            out.append(make_evidence(item.get('source','Synthetic bundle'), item.get('type','log'), item.get('resource',signal.component), item.get('excerpt',''), when, True, item.get('ref')))
        return out

class GitHubAdapter(SourceAdapter):
    name='GitHub'; source_type='github'
    def available(self): return bool(os.getenv('GITHUB_TOKEN'))
    def retrieve(self, signal):
        assert_read_only('read')
        if not self.available(): raise RuntimeError('GITHUB_TOKEN/repository configuration unavailable')
        # Connector is intentionally explicit about required repo config. No write API is exposed.
        repo=os.getenv('GITHUB_REPOSITORY')
        if not repo: raise RuntimeError('GITHUB_REPOSITORY is not configured')
        import httpx
        r=httpx.get(f'https://api.github.com/repos/{repo}/commits',headers={'Authorization':f"Bearer {os.getenv('GITHUB_TOKEN')}",'Accept':'application/vnd.github+json'},params={'per_page':5},timeout=8)
        r.raise_for_status()
        return [make_evidence(self.name,'commit',repo,{'sha':x['sha'],'message':x['commit']['message']},datetime.fromisoformat(x['commit']['author']['date'].replace('Z','+00:00')),False,x['html_url']) for x in r.json()]

class GoogleCloudAdapter(SourceAdapter):
    name='Google Cloud'; source_type='gcp'
    def available(self): return bool(os.getenv('GCP_PROJECT_ID') and os.getenv('GOOGLE_APPLICATION_CREDENTIALS'))
    def retrieve(self, signal):
        assert_read_only('read')
        if not self.available(): raise RuntimeError('GCP project or credentials unavailable')
        # Use official client library with bounded log retrieval only.
        from google.cloud import logging as cloud_logging
        client=cloud_logging.Client(project=os.getenv('GCP_PROJECT_ID'))
        entries=list(client.list_entries(filter_=f'resource.labels.project_id="{os.getenv("GCP_PROJECT_ID")}"',max_results=30))
        return [make_evidence(self.name,'log',str(e.resource),{'payload':e.payload,'severity':e.severity},e.timestamp,False) for e in entries]

class InstanaAdapter(SourceAdapter):
    name='IBM Instana'; source_type='instana'
    def available(self): return bool(os.getenv('INSTANA_BASE_URL') and os.getenv('INSTANA_API_TOKEN'))
    def retrieve(self, signal):
        assert_read_only('read')
        if not self.available(): raise RuntimeError('Instana URL or token unavailable')
        # No arbitrary URL or query construction: only configured base + approved endpoint.
        import httpx
        url=os.getenv('INSTANA_BASE_URL').rstrip('/')+'/api/application-monitoring/services'
        r=httpx.get(url,headers={'Authorization':f"apiToken {os.getenv('INSTANA_API_TOKEN')}",'Accept':'application/json'},timeout=8)
        r.raise_for_status()
        return [make_evidence(self.name,'service_catalog','services',r.json(),None,False,url)]

def configured_adapters(scenario):
    return [LocalBundleAdapter(scenario), GitHubAdapter(), GoogleCloudAdapter(), InstanaAdapter()]
