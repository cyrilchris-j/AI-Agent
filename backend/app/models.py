from datetime import datetime, timezone
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, ConfigDict

FailureDomain = Literal['data_pipeline','schema_contract','sql_transformation','gcp_service','auth_connectivity','infrastructure_config','api_dependency','data_quality','application_code','unknown']

class Signal(BaseModel):
    model_config = ConfigDict(extra='allow')
    incident_id: Optional[str] = None
    title: str = 'Unlabeled abnormal signal'
    observed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    component: str = 'unknown'
    description: str = ''
    metric: Optional[str] = None
    value: Optional[float] = None
    baseline: Optional[float] = None
    severity_hint: Optional[str] = None
    source: str = 'api'
    data_mode: str = 'live'
    context: dict[str, Any] = Field(default_factory=dict)

class Evidence(BaseModel):
    evidence_id: str
    source_name: str
    source_type: str
    resource_ref: str
    event_timestamp: Optional[datetime] = None
    retrieved_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    excerpt: Any
    content_hash: Optional[str] = None
    source_reference: Optional[str] = None
    redaction_status: str = 'checked'
    simulated: bool = False
    prompt_injection_detected: bool = False

class Hypothesis(BaseModel):
    hypothesis_id: str
    statement: str
    failure_domain: FailureDomain
    status: Literal['supported','rejected','unresolved'] = 'unresolved'
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)
    rationale: str = ''

class TraceEvent(BaseModel):
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    event_type: str
    step: str
    summary: str
    evidence_ids: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

class Diagnosis(BaseModel):
    root_cause: str
    symptom: str
    causal_chain: list[str]
    confidence_score: int = Field(ge=0, le=100)
    confidence_band: Literal['low','medium','high']
    confidence_reasons: list[str]
    supporting_evidence_ids: list[str]
    contradicting_evidence_ids: list[str]
    missing_information: list[str]
    unresolved_hypotheses: list[str]

class InvestigationResult(BaseModel):
    incident_id: str
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    data_mode: str
    detection: dict[str, Any]
    investigation: dict[str, Any]
    diagnosis: Diagnosis
    safety: dict[str, Any]
    usage: dict[str, Any]
    trace: list[TraceEvent]
    model_config = ConfigDict(extra='allow')

class RunRequest(BaseModel):
    signal: Optional[Signal] = None
    scenario_id: Optional[str] = None

