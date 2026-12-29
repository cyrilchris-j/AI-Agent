export type ApprovalStatus =
  | 'PENDING'
  | 'APPROVED'
  | 'REJECTED'
  | 'FURTHER_INVESTIGATION_REQUESTED';

export type ApprovalDecision = 'APPROVE' | 'REJECT' | 'REQUEST_FURTHER_INVESTIGATION';

export type Incident = {
  incident_id: string;
  created_at: string;
  data_mode: string;
  title: string;
  severity: string;
  outcome: string;
  failure_domain: string;
  component: string;
  confidence: number;
  duration_seconds?: number;
  root_cause?: string;
  approval_status?: ApprovalStatus;
  reviewer?: string | null;
  reviewed_at?: string | null;
  execution_status?: 'NOT_EXECUTED';
  risk_level?: string;
  recommended_action?: string;
  duplicate_alerts_count?: number;
  provider?: string;
  model?: string;
  model_invocations?: number;
  prompt_tokens?: number;
  completion_tokens?: number;
  tool_call_count?: number;
  process_cpu_seconds?: number;
  external_api_requests?: number;
  process_peak_rss_mib?: number;
};

export type Result = {
  incident_id: string;
  generated_at: string;
  data_mode: string;
  bundle_checksum?: string;
  deduplication?: {
    total_alerts: number;
    unique_alerts: number;
    duplicate_count: number;
    duplicate_fingerprints: string[];
  };
  detection: Record<string, any>;
  investigation: {
    hypotheses: any[];
    evidence: any[];
    timeline: any[];
    dependency_map: any;
    domain_scores?: Record<string, number>;
    tool_calls: number;
    source_errors: string[];
  };
  diagnosis: Record<string, any>;
  remediation?: {
    recommendation_id: string;
    action: string;
    affected_files_or_services: string[];
    current_observed_state: string;
    proposed_state: string;
    proposed_changes: Array<{
      target: string;
      change_type: string;
      current_state: string;
      proposed_state: string;
      patch_preview?: string | null;
    }>;
    proposed_patch?: string | null;
    justification: string;
    minimal_remediation_rationale: string;
    alternative_options: string[];
    execution_allowed: false;
  };
  risk_assessment?: {
    risk_level: 'Low' | 'Medium' | 'High' | 'Critical';
    probability: string;
    probability_rationale: string;
    operational_impact: string[];
    affected_services_and_dependencies: string[];
    possible_downtime: string;
    data_loss_or_integrity_risks: string;
    security_implications: string;
    business_impact: string[];
    assumptions: string[];
    unavailable_information: string[];
  };
  validation_plan?: {
    pre_remediation_checks: string[];
    expected_result: string;
    test_cases: string[];
    health_checks: string[];
    metrics_to_monitor: string[];
    log_conditions_to_verify: string[];
    acceptance_criteria: string[];
    post_remediation_verification_steps: string[];
  };
  rollback_plan?: {
    trigger_conditions: string[];
    previous_version_or_config: string;
    rollback_steps: string[];
    rollback_risks: string[];
    post_rollback_validation: string[];
  };
  approval_package?: Record<string, any>;
  approval?: {
    status: ApprovalStatus;
    reviewer?: string | null;
    reviewer_role?: string | null;
    timestamp?: string | null;
    comments?: string | null;
  };
  execution_status?: 'NOT_EXECUTED';
  follow_up_of?: string | null;
  safety: Record<string, any>;
  usage: Record<string, any>;
  trace: any[];
};

export type AuditLogEntry = {
  id: number;
  created_at: string;
  incident_id?: string | null;
  event_type: string;
  actor: string;
  actor_role: string;
  execution_status: string;
  summary: string;
  details: Record<string, any>;
};

export type UsageSummary = {
  total_investigations: number;
  total_model_invocations: number;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  total_tool_calls: number;
  total_duration_seconds?: number;
  external_api_requests?: number;
  remediations_executed: number;
  breakdown: Array<{
    provider: string;
    model: string;
    runs: number;
    model_invocations: number;
    prompt_tokens: number;
    completion_tokens: number;
    tool_calls: number;
  }>;
};
