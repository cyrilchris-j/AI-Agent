// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import App from './App';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const MOCK_INCIDENT_SUMMARY = {
  incident_id: 'inc-demo-100',
  created_at: '2026-12-26T10:00:00Z',
  data_mode: 'demo',
  title: 'Pipeline stalled',
  severity: 'high',
  outcome: 'incident',
  failure_domain: 'data_pipeline',
  component: 'orders-ingest',
  confidence: 70,
  duration_seconds: 0.02,
  approval_status: 'PENDING',
  execution_status: 'NOT_EXECUTED',
  risk_level: 'High',
};

const MOCK_RESULT = {
  incident_id: 'inc-demo-100',
  generated_at: '2026-12-26T10:00:00Z',
  data_mode: 'demo',
  detection: {
    outcome: 'incident',
    classification: 'data_pipeline',
    severity: 'high',
    first_affected_component: 'orders-ingest',
    symptom: 'Pipeline stalled',
  },
  investigation: {
    hypotheses: [
      {
        hypothesis_id: 'hyp-1',
        statement: 'Data pipeline failure affecting orders-ingest',
        failure_domain: 'data_pipeline',
        status: 'supported',
        supporting_evidence_ids: ['ev-1'],
        contradicting_evidence_ids: [],
        rationale: 'Corroborated by worker timeout log.',
      },
    ],
    evidence: [
      {
        evidence_id: 'ev-1',
        source_name: 'logs',
        source_type: 'application_log',
        resource_ref: 'orders-ingest',
        excerpt: 'Worker exited after upstream read timeout',
        simulated: true,
        redaction_status: 'checked',
      },
    ],
    timeline: [],
    dependency_map: { nodes: [{ id: 'orders-ingest', label: 'orders-ingest', affected: true }], edges: [], upstream: [], downstream: [], blast_radius: 'isolated' },
    tool_calls: 1,
    source_errors: [],
  },
  diagnosis: {
    root_cause: 'Data pipeline failure on orders-ingest',
    symptom: 'Pipeline stalled',
    causal_chain: ['orders-ingest'],
    confidence_score: 70,
    confidence_band: 'medium',
    confidence_reasons: ['1 supporting record'],
    supporting_evidence_ids: ['ev-1'],
    contradicting_evidence_ids: [],
    missing_information: [],
    unresolved_hypotheses: [],
    affected_components: ['orders-ingest'],
  },
  remediation: {
    recommendation_id: 'rem-1',
    action: 'Increase read_timeout_seconds to 45',
    affected_files_or_services: ['orders-ingest', 'config.yaml'],
    current_observed_state: 'read_timeout_seconds: 15',
    proposed_state: 'read_timeout_seconds: 45',
    proposed_changes: [],
    proposed_patch: '- read_timeout_seconds: 15\n+ read_timeout_seconds: 45',
    justification: 'Timeout exceeded during upstream latency spike.',
    minimal_remediation_rationale: 'Changes timeout config only.',
    alternative_options: ['Reduce batch_size'],
    execution_allowed: false,
  },
  risk_assessment: {
    risk_level: 'Medium',
    probability: 'Low-to-Medium (15–30% heuristic estimate)',
    probability_rationale: 'Heuristic',
    operational_impact: ['orders-ingest'],
    affected_services_and_dependencies: ['orders-ingest'],
    possible_downtime: 'None expected',
    data_loss_or_integrity_risks: 'Low',
    security_implications: 'None',
    business_impact: ['Unavailable'],
    assumptions: ['Manual apply only'],
    unavailable_information: [],
  },
  validation_plan: {
    pre_remediation_checks: ['Capture snapshot'],
    expected_result: 'Throughput recovers',
    test_cases: ['Dry run'],
    health_checks: ['GET /health'],
    metrics_to_monitor: ['rows_ingested_per_min'],
    log_conditions_to_verify: ['No timeouts'],
    acceptance_criteria: ['Zero errors for 15m'],
    post_remediation_verification_steps: ['Observe 15m'],
  },
  rollback_plan: {
    trigger_conditions: ['Error rate rises'],
    previous_version_or_config: 'read_timeout_seconds: 15',
    rollback_steps: ['Restore config'],
    rollback_risks: ['Original timeout recurs'],
    post_rollback_validation: ['Verify health'],
  },
  approval_package: {
    incident_id: 'inc-demo-100',
    incident_summary: 'Pipeline stalled',
    failure_class: 'data_pipeline',
    severity: 'high',
    root_cause: 'Data pipeline failure on orders-ingest',
    confidence: 70,
    execution_status: 'NOT_EXECUTED',
    approval: { status: 'PENDING', reviewer: null, timestamp: null, comments: null },
  },
  approval: { status: 'PENDING', reviewer: null, timestamp: null, comments: null },
  execution_status: 'NOT_EXECUTED',
  safety: { read_only: true, changes_applied: false },
  usage: { provider: 'mock', tool_call_count: 1, duration_seconds: 0.02 },
  trace: [],
};

describe('TraceRoot dashboard', () => {
  it('shows connection progress during cold starts and recovers after a manual retry', async () => {
    vi.useFakeTimers();
    let available = false;
    const fetchMock = vi.fn(async () => {
      if (!available) throw new TypeError('offline');
      return { ok: true, json: async () => [] };
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<MemoryRouter><App /></MemoryRouter>);
    expect(screen.getByText(/API connecting/)).toBeTruthy();
    await act(async () => { await vi.advanceTimersByTimeAsync(2000); });
    expect(screen.getByText(/Could not load incident history/)).toBeTruthy();
    available = true;
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Retry' })); });
    expect(screen.getByText('API connected')).toBeTruthy();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('keeps waiting for a slow server past the old 20 second cutoff', async () => {
    vi.useFakeTimers();
    vi.stubGlobal('fetch', vi.fn((_url, init) => new Promise((resolve, reject) => {
      init.signal.addEventListener('abort', () => reject(new DOMException('timeout', 'AbortError')));
      setTimeout(() => resolve({ ok: true, json: async () => [] }), 32000);
    })));
    render(<MemoryRouter><App /></MemoryRouter>);
    await act(async () => { await vi.advanceTimersByTimeAsync(25000); });
    expect(screen.getByText(/server may be waking up/)).toBeTruthy();
    expect(screen.queryByRole('alert')).toBeNull();
    await act(async () => { await vi.advanceTimersByTimeAsync(7000); });
    expect(screen.getByText('API connected')).toBeTruthy();
    expect(screen.queryByText(/server may be waking up/)).toBeNull();
  });

  it('renders the scenario lab and live website analyzer when API data is available', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: any) => ({
        ok: true,
        json: async () =>
          String(input).includes('/api/scenarios')
            ? [{ id: 'pipeline', title: 'Pipeline incident', failure_domain: 'data_pipeline', component: 'worker' }]
            : [],
      }))
    );
    render(
      <MemoryRouter initialEntries={['/scenarios']}>
        <App />
      </MemoryRouter>
    );
    expect(await screen.findByRole('heading', { name: 'Scenario Lab' })).toBeTruthy();
    expect(await screen.findByText('Pipeline incident')).toBeTruthy();
    expect(await screen.findByText(/Analyze Any Unknown Website or Live Error/i)).toBeTruthy();
    expect(await screen.findByLabelText(/Target website URL/i)).toBeTruthy();
  });

  it('collapses the sidebar cleanly without leaving an empty advisor box', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => [] })));
    const { container } = render(
      <MemoryRouter>
        <App />
      </MemoryRouter>
    );
    const view = within(container);
    expect(await view.findByText(/Advisor mode/)).toBeTruthy();
    fireEvent.click(view.getByRole('button', { name: 'Collapse sidebar' }));
    await waitFor(() => {
      expect(container.querySelector('.sidebar.closed')).toBeTruthy();
      expect(view.queryByText(/Advisor mode/)).toBeNull();
      expect(container.querySelector('.side-callout')).toBeNull();
      expect(view.getByRole('button', { name: 'Expand sidebar' })).toBeTruthy();
    });
  });

  it('renders Level 2 Approval Gate and submits APPROVE without execution', async () => {
    const fetchMock = vi.fn(async (input: any, init?: RequestInit) => {
      const url = String(input);
      if (url.includes('/approval') && init?.method === 'POST') {
        return {
          ok: true,
          json: async () => ({
            incident_id: 'inc-demo-100',
            approval: { status: 'APPROVED', reviewer: 'Demo reviewer', reviewer_role: 'lead_sre' },
            execution_status: 'NOT_EXECUTED',
            message: "Decision 'APPROVED' recorded. Remediation remains NOT_EXECUTED.",
          }),
        };
      }
      if (url.includes('/api/incidents/inc-demo-100')) {
        return { ok: true, json: async () => MOCK_RESULT };
      }
      if (url.includes('/api/incidents')) {
        return { ok: true, json: async () => [MOCK_INCIDENT_SUMMARY] };
      }
      return { ok: true, json: async () => ({}) };
    });
    vi.stubGlobal('fetch', fetchMock);

    render(
      <MemoryRouter initialEntries={['/approvals']}>
        <App />
      </MemoryRouter>
    );
    expect(await screen.findByRole('heading', { name: 'Approval Packages & Human Approval Gate' })).toBeTruthy();
    const approveBtn = await screen.findByRole('button', { name: /Approve recommendation/i });
    fireEvent.click(approveBtn);
    expect(await screen.findByText(/Remediation remains NOT_EXECUTED/i)).toBeTruthy();
  });

  it('renders Remediation Recommendations page with patch preview and validation plan', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: any) => {
        const url = String(input);
        if (url.includes('/api/incidents/inc-demo-100')) return { ok: true, json: async () => MOCK_RESULT };
        if (url.includes('/api/incidents')) return { ok: true, json: async () => [MOCK_INCIDENT_SUMMARY] };
        return { ok: true, json: async () => ({}) };
      })
    );

    const { container } = render(
      <MemoryRouter initialEntries={['/remediations']}>
        <App />
      </MemoryRouter>
    );
    expect(await screen.findByRole('heading', { name: 'Remediation Recommendations' })).toBeTruthy();
    expect(await screen.findByText(/Increase read_timeout_seconds to 45/i)).toBeTruthy();
    expect(await screen.findByText(/Validation plan \(proposed read-only\)/i)).toBeTruthy();
    expect(container.querySelector('.diff-line.diff-del')).toBeTruthy();
    expect(container.querySelector('.diff-line.diff-add')).toBeTruthy();
  });

  it('renders overview domain legend, context strip, and evidence filters cleanly', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: any) => {
        const url = String(input);
        if (url.includes('/api/incidents/inc-demo-100')) return { ok: true, json: async () => MOCK_RESULT };
        if (url.includes('/api/incidents')) return { ok: true, json: async () => [MOCK_INCIDENT_SUMMARY] };
        if (url.includes('/api/scenarios')) return { ok: true, json: async () => [] };
        if (url.includes('/api/integrations')) return { ok: true, json: async () => ({ sources: [] }) };
        return { ok: true, json: async () => ({}) };
      })
    );

    const { container } = render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>
    );
    expect((await screen.findAllByText('data pipeline')).length).toBeGreaterThanOrEqual(2);
    expect(container.querySelector('.domain-legend')).toBeTruthy();

    fireEvent.click(screen.getByRole('link', { name: 'Evidence Explorer' }));
    expect(await screen.findByRole('heading', { name: 'Evidence Explorer' })).toBeTruthy();
    expect(await screen.findByText(/Worker exited after upstream read timeout/i)).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'contradicting' }));
    expect(await screen.findByText(/No evidence records returned/i)).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'supporting' }));
    expect(await screen.findByText(/Worker exited after upstream read timeout/i)).toBeTruthy();
  });

  it('does not render OpenAI (ChatGPT) in Integrations & Settings', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: any) => {
        const url = String(input);
        if (url.includes('/api/integrations')) {
          return {
            ok: true,
            json: async () => ({
              provider_mode: 'auto',
              provider: 'multi',
              model: 'gemini-flash-latest',
              ai_providers: [
                { name: 'Google Gemini', key: 'gemini', configured: true, model: 'gemini-flash-latest' },
                { name: 'Groq', key: 'groq', configured: true, model: 'llama-3.3-70b-versatile' },
                { name: 'OpenAI (ChatGPT)', key: 'openai', configured: false, model: 'gpt-4o-mini' },
              ],
              sources: [],
            }),
          };
        }
        if (url.includes('/api/usage')) return { ok: true, json: async () => ({ breakdown: [] }) };
        if (url.includes('/api/audit-logs')) return { ok: true, json: async () => [] };
        return { ok: true, json: async () => [] };
      })
    );

    render(
      <MemoryRouter initialEntries={['/settings']}>
        <App />
      </MemoryRouter>
    );
    expect(await screen.findByText('Google Gemini')).toBeTruthy();
    expect(screen.getByText('Groq')).toBeTruthy();
    expect(screen.queryByText(/OpenAI \(ChatGPT\)/i)).toBeNull();
    expect(screen.queryByText('gpt-4o-mini')).toBeNull();
  });
});
