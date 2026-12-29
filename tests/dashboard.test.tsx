// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import App from '../src/App';
import { API } from '../src/api';

afterEach(cleanup);
vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} });

const decisions = [
  ['Approve recommendation', 'APPROVED'],
  ['Reject recommendation', 'REJECTED'],
  ['Request further investigation', 'FURTHER_INVESTIGATION_REQUESTED'],
];

// This suite requires the disposable server started by scripts/test_dashboard.py.
it.skipIf(!process.env.TRACEROOT_TEST_ORIGIN).each(decisions)('verifies %s against FastAPI', async (label, decision) => {
  expect(API).toBe(process.env.TRACEROOT_TEST_ORIGIN);
  expect(API).toMatch(/^http:\/\/127\.0\.0\.1:\d+$/);
  expect((await (await fetch(API + '/api/health')).json()).provider).toBe('mock');
  render(<MemoryRouter><App /></MemoryRouter>);
  await screen.findByText('API connected');
  fireEvent.click(screen.getByRole('button', { name: 'Investigate signal' }));
  await screen.findByText('Root cause diagnosis');
  expect(screen.getAllByText(/lane-rollup/).length).toBeGreaterThan(0);
  const url = (screen.getByText('Approval JSON').closest('a') as HTMLAnchorElement).href;
  const pkg = await (await fetch(url)).json();
  expect(pkg.approval.status).toBe('PENDING');
  expect(pkg.failure_class).toBe('sql_transformation');
  expect(pkg.recommended_remediation.proposed_patch).toContain('GROUP BY s.lane_id, s.hub_id');

  for (const section of ['Investigation Timeline', 'Evidence Explorer', 'Dependency Map', 'Investigation Trace', 'Remediation Recommendations']) {
    fireEvent.click(screen.getByRole('link', { name: section }));
    expect(await screen.findByRole('heading', { name: section })).toBeTruthy();
  }

  fireEvent.click(screen.getByRole('link', { name: 'Approval Packages' }));
  fireEvent.click(await screen.findByRole('button', { name: new RegExp(label) }));
  await screen.findByText(/Remediation remains NOT_EXECUTED/);
  const after = await (await fetch(url)).json();
  expect(after.approval.status).toBe(decision);
  expect(after.execution_status).toBe('NOT_EXECUTED');
  expect(after.safety.changes_applied).toBe(false);
  expect(after.investigation_trace.at(-1).event_type).toBe('approval_decision');

  if (decision === 'FURTHER_INVESTIGATION_REQUESTED') {
    fireEvent.click(await screen.findByRole('button', { name: /Run read-only re-investigation/ }));
    await waitFor(async () => {
      const [latest] = await (await fetch(API + '/api/incidents')).json();
      const follow = await (await fetch(API + '/api/incidents/' + latest.incident_id)).json();
      expect(follow.follow_up_of).toBe(pkg.incident_id);
      expect(follow.approval.status).toBe('PENDING');
      expect(follow.execution_status).toBe('NOT_EXECUTED');
    });
  }
}, 12000);
