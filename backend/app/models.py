from datetime import datetime, timezone
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field

FailureDomain = Literal[
    'data_pipeline',
    'schema_contract',
    'sql_transformation',
    'gcp_service',
    'service_degradation',
    'auth_connectivity',
    'infrastructure_config',
    'api_dependency',
    'data_quality',
    'application_code',
    'unknown',
]

ApprovalStatus = Literal['PENDING', 'APPROVED', 'REJECTED', 'FURTHER_INVESTIGATION_REQUESTED']
ApprovalDecision = Literal['APPROVE', 'REJECT', 'REQUEST_FURTHER_INVESTIGATION']
RiskLevel = Literal['Low', 'Medium', 'High', 'Critical']


class Signal(BaseModel):
    model_config = ConfigDict(extra='allow')
    incident_id: Optional[str] = Field(None, pattern=r'^[A-Za-z0-9_-]{1,80}$')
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


class IncidentBundle(BaseModel):
    model_config = ConfigDict(extra='allow')
    incident_id: Optional[str] = Field(None, pattern=r'^[A-Za-z0-9_-]{1,80}$')
    title: str
    service: Optional[str] = None
    component: str
    environment: str = 'staging'
    observed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    time_window: dict[str, Any] = Field(default_factory=dict)
    description: str = ''
    symptoms: list[str] = Field(default_factory=list)
    alerts: list[dict[str, Any]] = Field(default_factory=list)
    metrics: list[dict[str, Any]] = Field(default_factory=list)
    logs: list[dict[str, Any]] = Field(default_factory=list)
    events: list[dict[str, Any]] = Field(default_factory=list)
    dependencies: list[dict[str, Any]] = Field(default_factory=list)
    artifacts: list[dict[str, Any]] = Field(default_factory=list)
    business_context: dict[str, Any] = Field(default_factory=dict)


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
    stage: str = 'telemetry'


class Hypothesis(BaseModel):
    hypothesis_id: str
    statement: str
    failure_domain: FailureDomain
    status: Literal['supported', 'rejected', 'unresolved'] = 'unresolved'
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)
    rationale: str = ''
    confidence_impact: Optional[str] = None


class TraceEvent(BaseModel):
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    event_type: str
    step: str
    summary: str
    evidence_ids: list[str] = Field(default_factory=list)
    tool_or_source: Optional[str] = None
    operation: Optional[str] = None
    confidence_before: Optional[int] = None
    confidence_after: Optional[int] = None
    hypotheses_updated: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class Diagnosis(BaseModel):
    root_cause: str
    symptom: str
    causal_chain: list[str]
    confidence_score: int = Field(ge=0, le=100)
    confidence_band: Literal['low', 'medium', 'high']
    confidence_reasons: list[str]
    supporting_evidence_ids: list[str]
    contradicting_evidence_ids: list[str]
    missing_information: list[str]
    unresolved_hypotheses: list[str]
    affected_components: list[str] = Field(default_factory=list)
    alternative_hypotheses: list[dict[str, Any]] = Field(default_factory=list)


class ProposedChange(BaseModel):
    target: str
    change_type: str
    current_state: str
    proposed_state: str
    patch_preview: Optional[str] = None


class RemediationRecommendation(BaseModel):
    recommendation_id: str
    action: str
    affected_files_or_services: list[str] = Field(default_factory=list)
    current_observed_state: str
    proposed_state: str
    proposed_changes: list[ProposedChange] = Field(default_factory=list)
    proposed_patch: Optional[str] = None
    justification: str
    minimal_remediation_rationale: str
    alternative_options: list[str] = Field(default_factory=list)
    execution_allowed: Literal[False] = False


class RiskAssessment(BaseModel):
    risk_level: RiskLevel
    probability: str
    probability_rationale: str
    operational_impact: list[str] = Field(default_factory=list)
    affected_services_and_dependencies: list[str] = Field(default_factory=list)
    possible_downtime: str
    data_loss_or_integrity_risks: str
    security_implications: str
    business_impact: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    unavailable_information: list[str] = Field(default_factory=list)


class ValidationDetails(BaseModel):
    pre_remediation_checks: list[str] = Field(default_factory=list)
    expected_result: str
    test_cases: list[str] = Field(default_factory=list)
    health_checks: list[str] = Field(default_factory=list)
    metrics_to_monitor: list[str] = Field(default_factory=list)
    log_conditions_to_verify: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    post_remediation_verification_steps: list[str] = Field(default_factory=list)


class RollbackDetails(BaseModel):
    trigger_conditions: list[str] = Field(default_factory=list)
    previous_version_or_config: str
    rollback_steps: list[str] = Field(default_factory=list)
    rollback_risks: list[str] = Field(default_factory=list)
    post_rollback_validation: list[str] = Field(default_factory=list)


class ApprovalDecisionRecord(BaseModel):
    status: ApprovalStatus = 'PENDING'
    reviewer: Optional[str] = None
    reviewer_role: Optional[str] = None
    timestamp: Optional[datetime] = None
    comments: Optional[str] = None


class ApprovalActionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    decision: ApprovalDecision
    reviewer: str = Field(min_length=1, max_length=120, pattern=r'\S')
    reviewer_role: str = Field(default='lead_sre', min_length=1, max_length=60)
    comments: str = Field(default='', max_length=2000)
    execute: Optional[bool] = None


class ReinvestigateRequest(BaseModel):
    additional_evidence: Optional[IncidentBundle] = None
    reviewer: str = Field(default='Lead SRE', min_length=1, max_length=120)
    reviewer_role: str = Field(default='lead_sre', min_length=1, max_length=60)
    focus_notes: str = Field(default='', max_length=1000)


class ApprovalPackage(BaseModel):
    initial_signal: dict[str, Any] = Field(default_factory=dict)
    detection: dict[str, Any] = Field(default_factory=dict)
    causal_chain: list[str] = Field(default_factory=list)
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)
    investigation_trace: list[dict[str, Any]] = Field(default_factory=list)
    usage: dict[str, Any] = Field(default_factory=dict)
    safety: dict[str, Any] = Field(default_factory=dict)
    follow_up_of: Optional[str] = None
    package_version: str = '2.1.0'
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    incident_id: str
    incident_summary: str
    failure_class: str
    severity: str
    outcome: Literal['incident', 'false_alarm', 'uncertain']
    root_cause: str
    confidence: int = Field(ge=0, le=100)
    confidence_band: Literal['low', 'medium', 'high']
    confidence_justification: list[str] = Field(default_factory=list)
    affected_components: list[str] = Field(default_factory=list)
    incident_timeline: list[dict[str, Any]] = Field(default_factory=list)
    dependency_and_blast_radius: dict[str, Any] = Field(default_factory=dict)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    hypotheses: list[dict[str, Any]] = Field(default_factory=list)
    missing_evidence_and_limitations: list[str] = Field(default_factory=list)
    recommended_remediation: dict[str, Any]
    risk_assessment: dict[str, Any]
    validation_plan: list[str]
    validation_details: dict[str, Any] = Field(default_factory=dict)
    rollback_plan: list[str]
    rollback_details: dict[str, Any] = Field(default_factory=dict)
    execution_status: Literal['NOT_EXECUTED'] = 'NOT_EXECUTED'
    approval: ApprovalDecisionRecord = Field(default_factory=ApprovalDecisionRecord)
    approval_history: list[dict[str, Any]] = Field(default_factory=list)


class InvestigationResult(BaseModel):
    incident_id: str
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    data_mode: str
    bundle_checksum: Optional[str] = None
    deduplication: dict[str, Any] = Field(default_factory=dict)
    detection: dict[str, Any]
    investigation: dict[str, Any]
    diagnosis: Diagnosis
    remediation: Optional[RemediationRecommendation] = None
    risk_assessment: Optional[RiskAssessment] = None
    validation_plan: Optional[ValidationDetails] = None
    rollback_plan: Optional[RollbackDetails] = None
    approval_package: Optional[ApprovalPackage] = None
    approval: ApprovalDecisionRecord = Field(default_factory=ApprovalDecisionRecord)
    execution_status: Literal['NOT_EXECUTED'] = 'NOT_EXECUTED'
    follow_up_of: Optional[str] = None
    safety: dict[str, Any]
    usage: dict[str, Any]
    trace: list[TraceEvent]
    model_config = ConfigDict(extra='allow')


class RunRequest(BaseModel):
    platform: bool = False
    signal: Optional[Signal] = None
    bundle: Optional[IncidentBundle] = None
    scenario_id: Optional[str] = None
    target_url: Optional[str] = None
    raw_logs: Optional[str] = None
    investigation_notes: Optional[str] = None
