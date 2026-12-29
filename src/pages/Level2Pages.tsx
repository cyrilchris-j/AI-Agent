import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  Download,
  ExternalLink,
  FileText,
  Globe,
  HelpCircle,
  Lock,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Upload,
  Wrench,
  XCircle,
} from 'lucide-react';
import { API, postJson } from '../api';
import {
  DiffViewer,
  riskBadgeClass,
  statusBadgeClass,
} from '../components/UiHelpers';
import type { ApprovalDecision, Incident, Result } from '../types';

export { riskBadgeClass, statusBadgeClass };

export function RecommendationsPage({
  result,
  incidents,
  open,
}: {
  result: Result | null;
  incidents: Incident[];
  open: (id: string, targetPath?: string) => void;
}) {
  const nav = useNavigate();
  const [searchParams] = useSearchParams();
  const requestedId = searchParams.get('incident');

  useEffect(() => {
    if (requestedId && (!result || result.incident_id !== requestedId)) {
      open(requestedId, '/remediations');
    } else if (!result && incidents.length > 0) {
      open(incidents[0].incident_id, '/remediations');
    }
  }, [requestedId, incidents.length]);

  const rem = result?.remediation;
  const risk = result?.risk_assessment;
  const val = result?.validation_plan;
  const rb = result?.rollback_plan;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Remediation Recommendations</h1>
          <div className="muted">
            Minimal safe corrective proposals with diff previews, risk assessment, and unexecuted validation/rollback plans.
          </div>
        </div>
        <div className="row" style={{ flexWrap: 'wrap' }}>
          <select
            className="select"
            aria-label="Select incident for remediation"
            value={result?.incident_id || ''}
            onChange={(e) => e.target.value && open(e.target.value, '/remediations')}
          >
            <option value="">Select incident</option>
            {incidents.map((i) => (
              <option key={i.incident_id} value={i.incident_id}>
                {i.incident_id} · {i.component} ({i.approval_status || 'PENDING'})
              </option>
            ))}
          </select>
          {result && (
            <button
              type="button"
              className="btn primary"
              onClick={() => nav(`/approvals?incident=${result.incident_id}`)}
            >
              <ClipboardCheck size={14} /> Open Approval Gate
            </button>
          )}
        </div>
      </div>

      <div className="callout warn" style={{ marginBottom: 16 }}>
        <div className="row" style={{ gap: 10 }}>
          <Lock size={15} style={{ flexShrink: 0 }} />
          <span>
            <b>Strict Read-Only Boundary:</b> All recommendations below are unexecuted advisor proposals (
            <code>execution_status: NOT_EXECUTED</code>). Even after human approval, TraceRoot AI never runs scripts,
            patches, or service restarts.
          </span>
        </div>
      </div>

      {!result || !rem ? (
        <div className="card">
          <div className="empty">
            Select or run an investigation to inspect its remediation recommendation, risk assessment, and validation plan.
          </div>
        </div>
      ) : (
        <div className="grid detail-grid">
          <div className="stack">
            <div className="card">
              <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', marginBottom: 12 }}>
                <div className="row">
                  <Wrench size={16} color="#2563eb" />
                  <span className="section-title" style={{ margin: 0 }}>
                    Recommended Action (<code>{rem.recommendation_id}</code>)
                  </span>
                </div>
                <div className="row" style={{ gap: 6 }}>
                  <span className={`badge ${riskBadgeClass(risk?.risk_level)}`}>
                    Risk: {risk?.risk_level || 'Medium'}
                  </span>
                  <span className="badge demo">NOT_EXECUTED</span>
                </div>
              </div>

              <p style={{ fontSize: 14.5, fontWeight: 650, lineHeight: 1.55, margin: '0 0 10px', color: '#0f172a' }}>
                {rem.action}
              </p>

              <div className="row" style={{ flexWrap: 'wrap', gap: 6, marginBottom: 14 }}>
                <span className="muted" style={{ fontWeight: 600 }}>Affected targets:</span>
                {rem.affected_files_or_services.length ? (
                  rem.affected_files_or_services.map((t) => <code key={t}>{t}</code>)
                ) : (
                  <span className="muted">Not observed in telemetry</span>
                )}
              </div>

              <div className="grid dash-secondary" style={{ marginBottom: 14 }}>
                <div className="code-box">
                  <div className="code-label">Current observed state</div>
                  <pre>{rem.current_observed_state}</pre>
                </div>
                <div className="code-box">
                  <div className="code-label">Proposed target state (unexecuted)</div>
                  <pre>{rem.proposed_state}</pre>
                </div>
              </div>

              {rem.proposed_patch && (
                <div style={{ marginBottom: 14 }}>
                  <DiffViewer patch={rem.proposed_patch} title="Proposed patch preview (NOT APPLIED)" />
                </div>
              )}

              {rem.proposed_changes && rem.proposed_changes.length > 1 && (
                <div style={{ marginBottom: 14 }}>
                  <div className="subhead">Itemized change breakdown ({rem.proposed_changes.length})</div>
                  {rem.proposed_changes.map((chg, idx) => (
                    <div key={idx} className="evidence">
                      <div className="row" style={{ justifyContent: 'space-between' }}>
                        <code>{chg.target}</code>
                        <span className="badge">{chg.change_type}</span>
                      </div>
                      <p className="muted" style={{ margin: '6px 0 0' }}>
                        {chg.current_state} → {chg.proposed_state}
                      </p>
                    </div>
                  ))}
                </div>
              )}

              <div className="kv-block">
                <span className="kv-block-label">Technical justification</span>
                <span className="kv-block-value">{rem.justification}</span>
              </div>
              <div className="kv-block">
                <span className="kv-block-label">Why minimal</span>
                <span className="kv-block-value">{rem.minimal_remediation_rationale}</span>
              </div>

              <div style={{ marginTop: 12 }}>
                <div className="subhead">Alternative remediation options</div>
                <ul className="check-list">
                  {rem.alternative_options.map((opt, idx) => (
                    <li key={idx}>
                      <span className="check-dot" />
                      <span>{opt}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>

            {val && rb && (
              <div className="grid dash-secondary">
                <div className="card">
                  <div className="section-title">Validation plan (proposed read-only)</div>
                  <p className="muted" style={{ marginBottom: 10 }}>
                    <b>Expected result:</b> {val.expected_result}
                  </p>
                  <div className="subhead">Pre-remediation checks</div>
                  <ul className="check-list">
                    {val.pre_remediation_checks.map((x, i) => (
                      <li key={i}>
                        <span className="check-dot" />
                        <span>{x}</span>
                      </li>
                    ))}
                  </ul>
                  <div className="subhead">Health checks & metrics</div>
                  <ul className="check-list">
                    {[...val.health_checks, ...val.metrics_to_monitor].map((x, i) => (
                      <li key={i}>
                        <span className="check-dot" style={{ background: '#10b981' }} />
                        <span>{x}</span>
                      </li>
                    ))}
                  </ul>
                  <div className="subhead">Log verification & acceptance criteria</div>
                  <ul className="check-list">
                    {[...val.log_conditions_to_verify, ...val.acceptance_criteria].map((x, i) => (
                      <li key={i}>
                        <span className="check-dot" style={{ background: '#6366f1' }} />
                        <span>{x}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="card">
                  <div className="section-title">Rollback plan (proposed)</div>
                  <div className="subhead">Previous config / version</div>
                  <p className="muted" style={{ marginBottom: 10 }}>
                    {rb.previous_version_or_config}
                  </p>
                  <div className="subhead">Rollback triggers</div>
                  <ul className="check-list">
                    {rb.trigger_conditions.map((x, i) => (
                      <li key={i}>
                        <span className="check-dot" style={{ background: '#ef4444' }} />
                        <span>{x}</span>
                      </li>
                    ))}
                  </ul>
                  <div className="subhead">Proposed rollback steps</div>
                  <ul className="check-list">
                    {rb.rollback_steps.map((x, i) => (
                      <li key={i}>
                        <span className="step-num">{i + 1}</span>
                        <span>{x}</span>
                      </li>
                    ))}
                  </ul>
                  <div className="subhead">Rollback risks & post-rollback checks</div>
                  <ul className="check-list">
                    {[...rb.rollback_risks, ...rb.post_rollback_validation].map((x, i) => (
                      <li key={i}>
                        <span className="check-dot" style={{ background: '#f59e0b' }} />
                        <span>{x}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            )}
          </div>

          {risk && (
            <div className="stack">
              <div className="card">
                <div className="row" style={{ justifyContent: 'space-between', marginBottom: 10 }}>
                  <div className="section-title" style={{ margin: 0 }}>
                    Risk & Impact Assessment
                  </div>
                  <span className={`badge ${riskBadgeClass(risk.risk_level)}`}>{risk.risk_level}</span>
                </div>
                <div className="kv-block" style={{ borderTop: 0, paddingTop: 0 }}>
                  <span className="kv-block-label">Failure probability</span>
                  <span className="kv-block-value">
                    <b>{risk.probability}</b>
                  </span>
                </div>
                <p className="muted" style={{ margin: '4px 0 10px' }}>
                  {risk.probability_rationale}
                </p>
                <div className="subhead">Affected dependencies</div>
                <div className="row" style={{ flexWrap: 'wrap', marginBottom: 10, gap: 6 }}>
                  {risk.affected_services_and_dependencies.map((d) => (
                    <span key={d} className="pill">
                      {d}
                    </span>
                  ))}
                </div>
                <div className="kv-block">
                  <span className="kv-block-label">Possible downtime</span>
                  <span className="kv-block-value">{risk.possible_downtime}</span>
                </div>
                <div className="kv-block">
                  <span className="kv-block-label">Data integrity</span>
                  <span className="kv-block-value">{risk.data_loss_or_integrity_risks}</span>
                </div>
                <div className="kv-block">
                  <span className="kv-block-label">Security implications</span>
                  <span className="kv-block-value">{risk.security_implications}</span>
                </div>
                <div className="subhead">Operational & business impact</div>
                <ul className="check-list">
                  {[...risk.operational_impact, ...risk.business_impact].map((x, i) => (
                    <li key={i}>
                      <span className="check-dot" />
                      <span>{x}</span>
                    </li>
                  ))}
                </ul>
                <div className="subhead">Assumptions & unavailable data</div>
                <ul className="check-list">
                  {[...risk.assumptions, ...risk.unavailable_information].map((x, i) => (
                    <li key={i}>
                      <span className="check-dot" style={{ background: '#f59e0b' }} />
                      <span>{x}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </div>
      )}
    </>
  );
}

export function ApprovalsPage({
  result,
  incidents,
  open,
  refresh,
}: {
  result: Result | null;
  incidents: Incident[];
  open: (id: string, targetPath?: string) => void;
  refresh: () => Promise<void>;
}) {
  const nav = useNavigate();
  const [searchParams] = useSearchParams();
  const requestedId = searchParams.get('incident');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [reviewer, setReviewer] = useState('Demo reviewer');
  const [reviewerRole, setReviewerRole] = useState('lead_sre');
  const [reviewerToken, setReviewerToken] = useState('');
  const [comments, setComments] = useState('');
  const [extra, setExtra] = useState('');
  useEffect(() => {
    setExtra('');
    setComments('');
  }, [result?.incident_id]);
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);
  const [tab, setTab] = useState<'summary' | 'remediation' | 'risk' | 'json'>('summary');

  useEffect(() => {
    if (requestedId && (!result || result.incident_id !== requestedId)) {
      open(requestedId, '/approvals');
    } else if (!result && incidents.length > 0) {
      open(incidents[0].incident_id, '/approvals');
    }
  }, [requestedId, incidents.length]);

  const filtered = incidents.filter(
    (x) => statusFilter === 'ALL' || (x.approval_status || 'PENDING') === statusFilter
  );

  async function handleDecision(decision: ApprovalDecision) {
    if (!result) return;
    setSubmitting(true);
    setFeedback(null);
    try {
      const headers: Record<string, string> = {};
      if (reviewerToken.trim()) headers['X-Reviewer-Token'] = reviewerToken.trim();
      const resp = await postJson<any>(
        `/api/incidents/${result.incident_id}/approval`,
        {
          decision,
          reviewer: reviewer.trim() || 'Reviewer',
          reviewer_role: reviewerRole,
          comments: comments.trim(),
        },
        headers
      );
      setFeedback({
        kind: 'ok',
        text: resp.message || `Decision recorded (${resp.approval?.status}). Execution status: NOT_EXECUTED.`,
      });
      await refresh();
      await open(result.incident_id, '/approvals');
    } catch (err: any) {
      setFeedback({ kind: 'err', text: err.message || 'Approval request rejected by backend authorization.' });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleReinvestigate() {
    if (!result) return;
    setSubmitting(true);
    setFeedback(null);
    try {
      const headers: Record<string, string> = {};
      if (reviewerToken.trim()) headers['X-Reviewer-Token'] = reviewerToken.trim();
      const next = await postJson<Result>(
        `/api/incidents/${result.incident_id}/reinvestigate`,
        {
          reviewer: reviewer.trim() || 'Reviewer',
          reviewer_role: reviewerRole,
          focus_notes: comments.trim() || approval.comments || 'Requested further read-only verification.',
          additional_evidence: extra.trim() ? JSON.parse(extra) : undefined,
        },
        headers
      );
      setFeedback({
        kind: 'ok',
        text: `Started follow-up read-only investigation ${next.incident_id} from ${result.incident_id}. Execution remains disabled.`,
      });
      await refresh();
      await open(next.incident_id, '/approvals');
    } catch (err: any) {
      setFeedback({ kind: 'err', text: err.message });
    } finally {
      setSubmitting(false);
    }
  }

  const pkg = result?.approval_package || {};
  const approval = result?.approval || pkg.approval || { status: 'PENDING' };

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Approval Packages & Human Approval Gate</h1>
          <div className="muted">
            Inspect machine-readable & human-readable approval packages and record human decisions. Execution is permanently blocked.
          </div>
        </div>
        {result && (
          <div className="row" style={{ flexWrap: 'wrap' }}>
            <a
              className="btn"
              href={`${API}/api/incidents/${result.incident_id}/approval-package?download=1`}
              download={`${result.incident_id}-approval-package.json`}
            >
              <Download size={14} /> Package JSON
            </a>
            <a
              className="btn"
              href={`${API}/api/incidents/${result.incident_id}/approval-package/markdown?download=1`}
              download={`${result.incident_id}-approval-report.md`}
            >
              <FileText size={14} /> Markdown
            </a>
            <a
              className="btn"
              href={`${API}/api/incidents/${result.incident_id}/report`}
              target="_blank"
              rel="noreferrer"
            >
              <ExternalLink size={14} /> HTML Report
            </a>
          </div>
        )}
      </div>

      <div className="grid detail-grid">
        <div className="stack">
          <div className="card">
            <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', marginBottom: 12 }}>
              <div className="section-title" style={{ margin: 0 }}>
                Approval Queue ({filtered.length})
              </div>
              <div className="row" style={{ flexWrap: 'wrap', gap: 5 }}>
                {(['ALL', 'PENDING', 'APPROVED', 'REJECTED', 'FURTHER_INVESTIGATION_REQUESTED'] as const).map((st) => (
                  <button
                    key={st}
                    type="button"
                    className={`btn sm ${statusFilter === st ? 'primary' : ''}`}
                    onClick={() => setStatusFilter(st)}
                  >
                    {st === 'FURTHER_INVESTIGATION_REQUESTED' ? 'FURTHER INVEST.' : st}
                  </button>
                ))}
              </div>
            </div>
            {filtered.length ? (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Incident</th>
                      <th>Component</th>
                      <th>Severity</th>
                      <th>Risk</th>
                      <th>Approval</th>
                      <th>Execution</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.map((item) => (
                      <tr
                        key={item.incident_id}
                        onClick={() => open(item.incident_id, '/approvals')}
                        style={{
                          cursor: 'pointer',
                          background: result?.incident_id === item.incident_id ? '#eff6ff' : undefined,
                        }}
                      >
                        <td>
                          <a className="link">{item.incident_id}</a>
                        </td>
                        <td style={{ fontWeight: 550 }}>{item.component}</td>
                        <td>
                          <span className={`badge ${item.severity}`}>{item.severity}</span>
                        </td>
                        <td>
                          <span className={`badge ${riskBadgeClass(item.risk_level)}`}>
                            {item.risk_level || 'Medium'}
                          </span>
                        </td>
                        <td>
                          <span className={`badge ${statusBadgeClass(item.approval_status)}`}>
                            {item.approval_status || 'PENDING'}
                          </span>
                        </td>
                        <td>
                          <span className="badge demo">NOT_EXECUTED</span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="empty">No approval packages match the selected filter.</div>
            )}
          </div>

          {result && (
            <div className="card">
              <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', marginBottom: 14 }}>
                <div className="row" style={{ gap: 7 }}>
                  <span className="section-title" style={{ margin: 0 }}>
                    Package Inspector · <code>{result.incident_id}</code>
                  </span>
                  <span className={`badge ${statusBadgeClass(approval.status)}`}>{approval.status}</span>
                  <span className="badge demo">execution_status: NOT_EXECUTED</span>
                </div>
                <div className="row" style={{ gap: 5 }}>
                  {(['summary', 'remediation', 'risk', 'json'] as const).map((t) => (
                    <button
                      key={t}
                      type="button"
                      className={`btn sm ${tab === t ? 'primary' : ''}`}
                      onClick={() => setTab(t)}
                    >
                      {t === 'summary'
                        ? 'Diagnosis'
                        : t === 'remediation'
                          ? 'Remediation'
                          : t === 'risk'
                            ? 'Risk & Rollback'
                            : 'JSON Package'}
                    </button>
                  ))}
                </div>
              </div>

              {tab === 'summary' && (
                <div>
                  <p style={{ fontSize: 13.5, marginTop: 0, lineHeight: 1.55 }}>
                    <b>Incident summary:</b> {pkg.incident_summary || result.detection.symptom}
                  </p>
                  <p style={{ fontSize: 13.5, lineHeight: 1.55 }}>
                    <b>Root cause (<code>{pkg.failure_class || result.detection.classification}</code>):</b>{' '}
                    {result.diagnosis.root_cause}
                  </p>
                  <div className="row" style={{ flexWrap: 'wrap', gap: 6, marginBottom: 10 }}>
                    <span className="pill">
                      Confidence: <b>{result.diagnosis.confidence_score}/100 ({result.diagnosis.confidence_band})</b>
                    </span>
                    <span className="pill">
                      Affected: <b>{(result.diagnosis.affected_components || []).join(', ')}</b>
                    </span>
                  </div>
                  {(result.diagnosis.missing_information || []).length > 0 && (
                    <>
                      <div className="subhead">Evidence gaps</div>
                      <ul className="check-list">
                        {(result.diagnosis.missing_information || []).map((gap: string) => (
                          <li key={gap}>
                            <span className="check-dot" style={{ background: '#f59e0b' }} />
                            <span>{gap}</span>
                          </li>
                        ))}
                      </ul>
                    </>
                  )}
                  <div className="subhead">Hypotheses evaluated</div>
                  {result.investigation.hypotheses.map((h: any) => (
                    <div key={h.hypothesis_id} className="evidence">
                      <div className="row" style={{ justifyContent: 'space-between' }}>
                        <b style={{ fontSize: 12.5 }}>{h.statement}</b>
                        <span
                          className={`badge ${
                            h.status === 'supported' ? 'low' : h.status === 'rejected' ? 'high' : 'medium'
                          }`}
                        >
                          {h.status}
                        </span>
                      </div>
                      <p>{h.rationale}</p>
                    </div>
                  ))}
                </div>
              )}

              {tab === 'remediation' && result.remediation && (
                <div>
                  <p style={{ fontSize: 13.5, fontWeight: 650, marginTop: 0 }}>{result.remediation.action}</p>
                  <p className="muted">
                    <b>Targets:</b> {result.remediation.affected_files_or_services.join(', ')}
                  </p>
                  <p className="muted" style={{ marginBottom: 12 }}>
                    <b>Justification:</b> {result.remediation.justification}
                  </p>
                  {result.remediation.proposed_patch && (
                    <DiffViewer patch={result.remediation.proposed_patch} title="Proposed patch (unexecuted)" />
                  )}
                </div>
              )}

              {tab === 'risk' && result.risk_assessment && result.validation_plan && result.rollback_plan && (
                <div>
                  <div className="row" style={{ marginBottom: 10 }}>
                    <span className={`badge ${riskBadgeClass(result.risk_assessment.risk_level)}`}>
                      Risk: {result.risk_assessment.risk_level}
                    </span>
                    <span className="pill">{result.risk_assessment.probability}</span>
                  </div>
                  <div className="kv-block" style={{ borderTop: 0, paddingTop: 0 }}>
                    <span className="kv-block-label">Possible downtime</span>
                    <span className="kv-block-value">{result.risk_assessment.possible_downtime}</span>
                  </div>
                  <div className="kv-block">
                    <span className="kv-block-label">Data integrity</span>
                    <span className="kv-block-value">{result.risk_assessment.data_loss_or_integrity_risks}</span>
                  </div>
                  <div className="kv-block">
                    <span className="kv-block-label">Security</span>
                    <span className="kv-block-value">{result.risk_assessment.security_implications}</span>
                  </div>
                  <div className="subhead">
                    Validation checks (
                    {result.validation_plan.pre_remediation_checks.length +
                      result.validation_plan.acceptance_criteria.length}
                    )
                  </div>
                  <ul className="check-list">
                    {[
                      ...result.validation_plan.pre_remediation_checks,
                      ...result.validation_plan.acceptance_criteria,
                    ].map((x, i) => (
                      <li key={i}>
                        <span className="check-dot" />
                        <span>{x}</span>
                      </li>
                    ))}
                  </ul>
                  <div className="subhead">Rollback plan ({result.rollback_plan.previous_version_or_config})</div>
                  <ul className="check-list">
                    {result.rollback_plan.rollback_steps.map((x, i) => (
                      <li key={i}>
                        <span className="step-num">{i + 1}</span>
                        <span>{x}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {tab === 'json' && (
                <div className="code-box">
                  <div className="code-label">Validated JSON Approval Package</div>
                  <pre style={{ maxHeight: 440, overflow: 'auto' }}>{JSON.stringify(pkg, null, 2)}</pre>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="stack">
          <div className="card">
            <div className="row" style={{ justifyContent: 'space-between', marginBottom: 10 }}>
              <div className="section-title" style={{ margin: 0 }}>
                Human Approval Gate
              </div>
              <ShieldAlert size={16} color="#2563eb" />
            </div>
            <div className="callout" style={{ marginBottom: 12 }}>
              <ShieldCheck size={14} style={{ verticalAlign: 'text-bottom', marginRight: 6 }} />
              <b>Safety Guarantee:</b> Approving records human authorization only. No automated script, SQL mutation,
              config patch, or deployment will run.
            </div>

            {result ? (
              <>
                <div className="settings-row">
                  <span>Current status</span>
                  <span className={`badge ${statusBadgeClass(approval.status)}`}>{approval.status}</span>
                </div>
                <div className="settings-row">
                  <span>Execution status</span>
                  <span className="badge demo">NOT_EXECUTED</span>
                </div>
                {approval.reviewer && (
                  <div className="settings-row">
                    <span>Last reviewed by</span>
                    <b>
                      {approval.reviewer} ({approval.reviewer_role})
                    </b>
                  </div>
                )}

                <div className="subhead">Reviewer credentials</div>
                <div className="stack" style={{ gap: 8, marginBottom: 12 }}>
                  <input
                    className="input"
                    aria-label="Reviewer identity"
                    placeholder="Reviewer name"
                    value={reviewer}
                    onChange={(e) => setReviewer(e.target.value)}
                  />
                  <select
                    className="select"
                    aria-label="Reviewer role"
                    value={reviewerRole}
                    onChange={(e) => setReviewerRole(e.target.value)}
                  >
                    <option value="lead_sre">Lead SRE (Authorized)</option>
                    <option value="incident_commander">Incident Commander (Authorized)</option>
                    <option value="reviewer">Reviewer (Authorized)</option>
                    <option value="observer">Observer (Read-Only · Blocked)</option>
                  </select>
                  <input
                    className="input"
                    type="password"
                    placeholder="Optional APPROVAL_API_TOKEN"
                    value={reviewerToken}
                    onChange={(e) => setReviewerToken(e.target.value)}
                  />
                </div>

                <label className="subhead" style={{ display: 'block' }}>
                  Reviewer comments / investigation guidance
                </label>
                <textarea
                  className="input"
                  rows={3}
                  style={{ width: '100%', resize: 'vertical', marginBottom: 12 }}
                  placeholder="Add rationale, preconditions, or requests for further read-only evidence..."
                  value={comments}
                  onChange={(e) => setComments(e.target.value)}
                />

                <div className="stack" style={{ gap: 8 }}>
                  <button
                    type="button"
                    className="btn approve-btn"
                    disabled={submitting || approval.status !== 'PENDING'}
                    onClick={() => handleDecision('APPROVE')}
                  >
                    <CheckCircle2 size={15} /> Approve recommendation (No execution)
                  </button>
                  <button
                    type="button"
                    className="btn reject-btn"
                    disabled={submitting || approval.status !== 'PENDING'}
                    onClick={() => handleDecision('REJECT')}
                  >
                    <XCircle size={15} /> Reject recommendation
                  </button>
                  <button
                    type="button"
                    className="btn"
                    disabled={submitting || approval.status !== 'PENDING'}
                    onClick={() => handleDecision('REQUEST_FURTHER_INVESTIGATION')}
                  >
                    <HelpCircle size={15} /> Request further investigation
                  </button>
                  {approval.status === 'FURTHER_INVESTIGATION_REQUESTED' && (
                    <label className="muted">
                      Additional incident bundle (optional JSON)
                      <textarea
                        className="input"
                        style={{ width: '100%', marginTop: 4, fontFamily: 'var(--mono)', fontSize: 11.5 }}
                        rows={4}
                        value={extra}
                        onChange={(e) => setExtra(e.target.value)}
                        placeholder="Paste additional logs or metrics as an incident bundle"
                      />
                    </label>
                  )}
                  {approval.status === 'FURTHER_INVESTIGATION_REQUESTED' && (
                    <button
                      type="button"
                      className="btn primary"
                      disabled={submitting}
                      onClick={handleReinvestigate}
                    >
                      <RefreshCw size={14} /> Run read-only re-investigation
                    </button>
                  )}
                </div>

                {feedback && (
                  <div className={`callout ${feedback.kind === 'err' ? 'warn' : ''}`} style={{ marginTop: 12 }} role="status">
                    {feedback.kind === 'err' ? (
                      <AlertTriangle size={14} style={{ verticalAlign: 'text-bottom', marginRight: 6 }} />
                    ) : null}
                    {feedback.text}
                  </div>
                )}
              </>
            ) : (
              <div className="empty">Select an approval package to review.</div>
            )}
          </div>

          {result && (pkg.approval_history?.length ?? 0) > 0 && (
            <div className="card">
              <div className="section-title">Approval Decision History</div>
              {pkg.approval_history.map((entry: any, i: number) => (
                <div key={i} className="evidence">
                  <div className="row" style={{ justifyContent: 'space-between' }}>
                    <b style={{ fontSize: 12.5 }}>{entry.status}</b>
                    <span className="badge demo">{entry.execution_status || 'NOT_EXECUTED'}</span>
                  </div>
                  <div className="muted">
                    {entry.reviewer} ({entry.reviewer_role}) · {new Date(entry.timestamp).toLocaleString()}
                  </div>
                  {entry.comments && <p>{entry.comments}</p>}
                </div>
              ))}
            </div>
          )}

          {result && (
            <button type="button" className="btn" onClick={() => nav(`/incidents/${result.incident_id}`)}>
              View full incident diagnosis
            </button>
          )}
        </div>
      </div>
    </>
  );
}

const SAMPLE_UNSEEN_BUNDLE = {
  title: 'Inventory API throttled after partner burst',
  component: 'inventory-sync',
  environment: 'production',
  observed_at: '2026-12-26T10:15:00Z',
  description: 'Sync workers receiving HTTP 429 from partner warehouse API during inventory sweep.',
  alerts: [
    {
      alert_id: 'al-custom-1',
      fingerprint: 'inventory-sync:429',
      name: 'Partner API throttling',
      component: 'inventory-sync',
      metric: 'http_429_rate',
      timestamp: '2026-12-26T10:12:00Z',
      message: 'HTTP 429 rate 35%',
    },
    {
      alert_id: 'al-custom-2',
      fingerprint: 'inventory-sync:429',
      name: 'Partner API throttling',
      component: 'inventory-sync',
      metric: 'http_429_rate',
      timestamp: '2026-12-26T10:13:00Z',
      message: 'Duplicate alert: HTTP 429 rate 35%',
    },
  ],
  metrics: [
    {
      name: 'http_429_ratio',
      resource: 'inventory-sync',
      value: 35,
      baseline: 0.2,
      unit: '%',
      timestamp: '2026-12-26T10:12:00Z',
      summary: 'HTTP 429 rate jumped to 35% while latency increased.',
    },
  ],
  logs: [
    {
      source: 'logs',
      type: 'application_log',
      resource: 'inventory-sync',
      timestamp: '2026-12-26T10:11:00Z',
      excerpt: 'Upstream API returned HTTP 429 Too Many Requests; Retry-After: 20.',
    },
  ],
  dependencies: [
    {
      source: 'partner-warehouse-api',
      target: 'inventory-sync',
      relationship: 'upstream API',
      timestamp: '2026-12-26T10:11:00Z',
      evidence: 'inventory-sync polls partner-warehouse-api',
    },
  ],
};

export function CustomBundleRunner({
  onRunBundle,
  onRunLive,
}: {
  onRunBundle: (bundle: Record<string, any>) => Promise<void>;
  onRunLive: (payload: {
    target_url?: string;
    raw_logs?: string;
    signal?: { component?: string; title?: string; description?: string };
  }) => Promise<void>;
}) {
  const [mode, setMode] = useState<'live' | 'json'>('live');
  const [targetUrl, setTargetUrl] = useState('');
  const [component, setComponent] = useState('');
  const [symptom, setSymptom] = useState('');
  const [rawLogs, setRawLogs] = useState('');
  const [rawJson, setRawJson] = useState(JSON.stringify(SAMPLE_UNSEEN_BUNDLE, null, 2));
  const [error, setError] = useState('');
  const [running, setRunning] = useState(false);

  async function handleLiveSubmit() {
    setError('');
    if (!targetUrl.trim() && !rawLogs.trim() && !symptom.trim()) {
      setError('Enter a website URL, error logs, or symptom description to investigate.');
      return;
    }
    try {
      setRunning(true);
      await onRunLive({
        target_url: targetUrl.trim() || undefined,
        raw_logs: rawLogs.trim() || undefined,
        signal: {
          component: component.trim() || undefined,
          title: symptom.trim() || (targetUrl.trim() ? `Live probe on ${targetUrl.trim()}` : 'Live incident investigation'),
          description:
            symptom.trim() ||
            (rawLogs.trim() ? rawLogs.trim().slice(0, 240) : `Read-only live investigation of ${targetUrl.trim()}`),
        },
      });
    } catch (e: any) {
      setError(e.message || 'Live investigation failed');
    } finally {
      setRunning(false);
    }
  }

  async function handleJsonSubmit() {
    setError('');
    try {
      const parsed = JSON.parse(rawJson);
      setRunning(true);
      await onRunBundle(parsed);
    } catch (e: any) {
      setError(e.message || 'Invalid JSON bundle');
    } finally {
      setRunning(false);
    }
  }

  function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') setRawJson(reader.result);
    };
    reader.readAsText(file);
  }

  return (
    <div id="live-analyzer" className="card" style={{ marginBottom: 18 }}>
      <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', marginBottom: 14 }}>
        <div>
          <h3 className="card-title">
            <Globe size={16} color="#059669" />
            <span>Analyze Any Unknown Website or Live Error</span>
            <span className="badge low">LIVE READ-ONLY</span>
          </h3>
          <div className="card-sub" style={{ marginBottom: 0 }}>
            Probe any public URL (SSRF-safe GET), paste raw logs/stack traces, or upload an unseen JSON bundle for autonomous diagnosis.
          </div>
        </div>
        <div className="row">
          <button
            type="button"
            className={`btn sm ${mode === 'live' ? 'primary' : ''}`}
            onClick={() => {
              setMode('live');
              setError('');
            }}
          >
            Website URL & Raw Logs
          </button>
          <button
            type="button"
            className={`btn sm ${mode === 'json' ? 'primary' : ''}`}
            onClick={() => {
              setMode('json');
              setError('');
            }}
          >
            JSON Bundle
          </button>
        </div>
      </div>

      {mode === 'live' ? (
        <div>
          <div className="grid dash-secondary" style={{ marginBottom: 10 }}>
            <div>
              <label className="subhead" style={{ display: 'block', marginTop: 0 }}>
                Target Website / Endpoint URL (optional, read-only GET)
              </label>
              <input
                className="input"
                aria-label="Target website URL"
                placeholder="https://example.com or https://your-api.com/health"
                style={{ width: '100%' }}
                value={targetUrl}
                onChange={(e) => setTargetUrl(e.target.value)}
              />
            </div>
            <div>
              <label className="subhead" style={{ display: 'block', marginTop: 0 }}>
                Service / Component Name (optional)
              </label>
              <input
                className="input"
                aria-label="Service or component name"
                placeholder="Auto-detected from URL or e.g. checkout-api"
                style={{ width: '100%' }}
                value={component}
                onChange={(e) => setComponent(e.target.value)}
              />
            </div>
          </div>

          <label className="subhead" style={{ display: 'block' }}>
            Observed Symptom / Error Summary
          </label>
          <input
            className="input"
            aria-label="Observed symptom"
            placeholder="e.g. Website returning 503 error or slow checkout response"
            style={{ width: '100%', marginBottom: 10 }}
            value={symptom}
            onChange={(e) => setSymptom(e.target.value)}
          />

          <label className="subhead" style={{ display: 'block' }}>
            Raw Error Logs / Console Output / Stack Trace (optional, plain text)
          </label>
          <textarea
            className="input"
            aria-label="Raw error logs"
            rows={5}
            placeholder="Paste raw server logs, HTTP errors, traceback lines, or SQL error messages here..."
            style={{ width: '100%', fontFamily: 'var(--mono)', fontSize: 11.5, marginBottom: 12 }}
            value={rawLogs}
            onChange={(e) => setRawLogs(e.target.value)}
          />

          {error && (
            <div className="callout warn" style={{ marginBottom: 12 }}>
              {error}
            </div>
          )}

          <div className="row" style={{ flexWrap: 'wrap' }}>
            <button type="button" className="btn primary" disabled={running} onClick={handleLiveSubmit}>
              {running ? 'Probing & analyzing…' : 'Probe & Analyze Live Target'}
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => {
                setTargetUrl('https://httpbin.org/status/503');
                setComponent('external-checkout-site');
                setSymptom('Unknown website returning HTTP 503 Service Unavailable');
                setRawLogs('2026-12-26T22:55:00Z ERROR upstream gateway returned 503 Service Unavailable');
                setError('');
              }}
            >
              Load Live 503 Test URL
            </button>
          </div>
        </div>
      ) : (
        <div>
          <div className="row" style={{ justifyContent: 'flex-end', marginBottom: 8 }}>
            <label className="btn sm" style={{ cursor: 'pointer' }}>
              <Upload size={14} /> Load .json file
              <input type="file" accept=".json,application/json" style={{ display: 'none' }} onChange={handleFileUpload} />
            </label>
          </div>
          <textarea
            className="input"
            aria-label="Custom incident bundle JSON"
            rows={10}
            style={{ width: '100%', fontFamily: 'var(--mono)', fontSize: 11.5, marginBottom: 12 }}
            value={rawJson}
            onChange={(e) => setRawJson(e.target.value)}
          />
          {error && (
            <div className="callout warn" style={{ marginBottom: 12 }}>
              {error}
            </div>
          )}
          <div className="row">
            <button type="button" className="btn primary" disabled={running} onClick={handleJsonSubmit}>
              {running ? 'Investigating…' : 'Investigate custom bundle'}
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => setRawJson(JSON.stringify(SAMPLE_UNSEEN_BUNDLE, null, 2))}
            >
              Reset unseen sample
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
