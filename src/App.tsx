import dispatchSignal from '../platform/signal.json';
import { createContext, useContext, useEffect, useRef, useState } from 'react';
import { NavLink, Route, Routes, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  Bell,
  CheckCircle2,
  ChevronLeft,
  ClipboardCheck,
  Clock3,
  Download,
  ExternalLink,
  FileText,
  Filter,
  GitBranch,
  LayoutDashboard,
  Lock,
  Menu,
  Search,
  Settings,
  ShieldCheck,
  Siren,
  Workflow,
  Wrench,
  Zap,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Background, Controls, ReactFlow, Position, MarkerType, type Edge, type Node } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { API, getJson, postJson } from './api';
import {
  ApprovalsPage,
  CustomBundleRunner,
  RecommendationsPage,
  riskBadgeClass,
  statusBadgeClass,
} from './pages/Level2Pages';
import type { AuditLogEntry, Incident, Result, UsageSummary } from './types';

const links = [
  ['Overview', LayoutDashboard, '/'],
  ['Incident Explorer', Siren, '/incidents'],
  ['Investigation Timeline', Clock3, '/timeline'],
  ['Evidence Explorer', FileText, '/evidence'],
  ['Dependency Map', GitBranch, '/dependencies'],
  ['Investigation Trace', Workflow, '/trace'],
  ['Scenario Lab', Zap, '/scenarios'],
  ['Remediation Recommendations', Wrench, '/remediations'],
  ['Approval Packages', ClipboardCheck, '/approvals'],
  ['Integrations & Settings', Settings, '/settings'],
] as const;

const RetryContext = createContext(0);

function App() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [selected, setSelected] = useState<Result | null>(null);
  const [apiError, setApiError] = useState('');
  const [actionError, setActionError] = useState('');
  const [connecting, setConnecting] = useState(true);
  const [slow, setSlow] = useState(false);
  const [retry, setRetry] = useState(0);
  const latestRefresh = useRef(0);
  const nav = useNavigate();

  const refresh = async () => {
    const request = ++latestRefresh.current;
    try {
      const list = await getJson<Incident[]>('/api/incidents');
      if (request !== latestRefresh.current) return;
      if (!Array.isArray(list)) throw new Error('Unexpected incident list. Check VITE_API_URL.');
      setIncidents(list);
      setApiError('');
    } catch (e: any) {
      if (request === latestRefresh.current) setApiError(e.message);
    } finally {
      if (request === latestRefresh.current) setConnecting(false);
    }
  };

  useEffect(() => {
    refresh();
  }, [retry]);

  useEffect(() => {
    if (!connecting) return;
    const timer = setTimeout(() => setSlow(true), 4000);
    return () => clearTimeout(timer);
  }, [connecting]);

  async function runScenario(id: string) {
    try {
      setActionError('');
      const r = await postJson<Result>('/api/investigations', id === 'platform' ? { platform: true, signal: dispatchSignal } : { scenario_id: id });
      setSelected(r);
      nav(`/incidents/${r.incident_id}`);
      void refresh();
    } catch (e: any) {
      setActionError(e.message);
    }
  }

  async function runCustomBundle(bundle: Record<string, any>) {
    setActionError('');
    const r = await postJson<Result>('/api/investigations', { bundle });
    setSelected(r);
    nav(`/incidents/${r.incident_id}`);
    void refresh();
  }

  async function runLiveTarget(payload: {
    target_url?: string;
    raw_logs?: string;
    signal?: { component?: string; title?: string; description?: string };
  }) {
    setActionError('');
    const r = await postJson<Result>('/api/investigations', payload);
    setSelected(r);
    nav(`/incidents/${r.incident_id}`);
    void refresh();
  }

  async function openIncident(id: string, targetPath?: string) {
    try {
      setActionError('');
      const r = await getJson<Result>(`/api/incidents/${id}`);
      setSelected(r);
      if (targetPath) {
        nav(`${targetPath}?incident=${id}`);
      } else {
        nav(`/incidents/${id}`);
      }
    } catch (e: any) {
      setActionError(e.message);
    }
  }

  const handleToggleSidebar = () => {
    if (typeof window !== 'undefined' && window.innerWidth <= 980) {
      setMobileOpen((v) => !v);
    } else {
      setCollapsed((v) => !v);
    }
  };

  const renderNavItems = (closeMobile?: boolean) =>
    links.map(([label, Icon, path]) => (
      <NavLink
        key={path}
        to={path}
        end={path === '/'}
        title={collapsed ? label : undefined}
        onClick={closeMobile ? () => setMobileOpen(false) : undefined}
        className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}
      >
        <Icon size={17} />
        <span>{label}</span>
      </NavLink>
    ));

  return (
    <div className="shell">
      <aside className={`sidebar ${collapsed ? 'closed' : ''}`}>
        <div className="brand">
          <div className="brand-mark">
            <Activity size={20} />
          </div>
          {!collapsed && (
            <span className="brand-name">
              TraceRoot <span style={{ fontWeight: 450 }}>AI</span>
            </span>
          )}
        </div>
        <div className="nav-label">Workspace</div>
        {renderNavItems()}
        <div className="side-bottom">
          {!collapsed && (
            <div className="callout side-callout">
              <ShieldCheck size={15} />
              <span>Advisor mode · Read only</span>
            </div>
          )}
          <button
            type="button"
            className="nav-item nav-toggle"
            onClick={() => setCollapsed((v) => !v)}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            <ChevronLeft
              size={17}
              style={{ transform: collapsed ? 'rotate(180deg)' : undefined }}
            />
            <span>Collapse</span>
          </button>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div className="top-left">
            <button
              type="button"
              className="btn"
              style={{ padding: 8 }}
              onClick={handleToggleSidebar}
              aria-label="Toggle sidebar"
            >
              <Menu size={16} />
            </button>
            <div className="search">
              <Search size={15} />
              <input
                placeholder="Search incidents, resources, root causes..."
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && nav('/incidents')}
              />
            </div>
          </div>
          <div className="top-right">
            <span className="badge demo" title="Execution is permanently disabled in backend policy">
              <Lock size={11} style={{ marginRight: 4 }} /> Read-Only · NOT_EXECUTED
            </span>
            <span className="top-status row muted">
              <span
                style={{
                  height: 7,
                  width: 7,
                  borderRadius: 8,
                  background: !connecting && !apiError ? '#35a36c' : '#d89131',
                }}
              />
              API {connecting ? 'connecting…' : apiError ? 'unavailable' : 'connected'}
            </span>
            <button
              type="button"
              className="btn"
              aria-label="Pending approvals"
              onClick={() => nav('/approvals')}
            >
              <Bell size={16} />
            </button>
            <div className="brand-mark" style={{ borderRadius: 99, width: 31, height: 31, fontSize: 11 }}>
              TR
            </div>
          </div>
        </header>

        {mobileOpen && <nav className="mobile-nav">{renderNavItems(true)}</nav>}

        <div className="content">
          {connecting && slow && (
            <div role="status" className="callout api-banner">
              Connecting to the API. The server may be waking up. This page will update automatically.
            </div>
          )}
          {apiError && (
            <div role="alert" className="callout warn api-banner">
              <span className="api-banner-text">Could not load incident history. {apiError}</span>
              <button type="button" className="btn" onClick={() => {
                setApiError('');
                setSlow(false);
                setConnecting(true);
                setRetry(value => value + 1);
              }}>Retry</button>
            </div>
          )}
          {actionError && (
            <div role="alert" className="callout warn api-banner">
              <span className="api-banner-text">Request failed. {actionError}</span>
              <button type="button" className="btn" onClick={() => setActionError('')}>Dismiss</button>
            </div>
          )}

          <RetryContext.Provider value={retry}>
            <Routes>
              <Route path="/" element={<Overview incidents={incidents} run={runScenario} open={openIncident} />} />
              <Route
                path="/incidents"
                element={<Explorer incidents={incidents} query={query} open={openIncident} />}
              />
              <Route path="/incidents/:id" element={<Detail result={selected} open={openIncident} />} />
              <Route
                path="/timeline"
                element={<Timeline result={selected} incidents={incidents} open={openIncident} />}
              />
              <Route
                path="/evidence"
                element={<EvidencePage result={selected} incidents={incidents} open={openIncident} />}
              />
              <Route
                path="/dependencies"
                element={<Dependencies result={selected} incidents={incidents} open={openIncident} />}
              />
              <Route
                path="/trace"
                element={<TracePage result={selected} incidents={incidents} open={openIncident} />}
              />
              <Route
                path="/scenarios"
                element={<ScenarioLab run={runScenario} onRunBundle={runCustomBundle} onRunLive={runLiveTarget} />}
              />
              <Route
                path="/remediations"
                element={<RecommendationsPage result={selected} incidents={incidents} open={openIncident} />}
              />
              <Route
                path="/approvals"
                element={
                  <ApprovalsPage result={selected} incidents={incidents} open={openIncident} refresh={refresh} />
                }
              />
              <Route path="/settings" element={<SettingsPage />} />
              <Route path="*" element={<Overview incidents={incidents} run={runScenario} open={openIncident} />} />
            </Routes>
          </RetryContext.Provider>
        </div>
      </main>
    </div>
  );
}

function PageHead({ title, sub, action }: { title: string; sub: string; action?: any }) {
  return (
    <div className="page-head">
      <div>
        <h1>{title}</h1>
        <div className="muted">{sub}</div>
      </div>
      {action}
    </div>
  );
}

function Stat({
  title,
  value,
  note,
  Icon,
}: {
  title: string;
  value: string | number;
  note: string;
  Icon: any;
}) {
  return (
    <div className="card">
      <div className="stat-top">
        <span>{title}</span>
        <Icon size={16} />
      </div>
      <div className="stat-value">{value}</div>
      <div className="stat-note">{note}</div>
    </div>
  );
}

function PlatformAlert({ run }: { run: (id: string) => void }) {
  const [busy, setBusy] = useState(false);
  return (
    <section className="signal-preview">
      <div>
        <div className="signal-source"><Activity size={15} /> SIMULATED PLATFORM · {dispatchSignal.component}</div>
        <h2>{dispatchSignal.title}</h2>
        <p>{dispatchSignal.description}</p>
        <p>Start with this alert. TraceRoot will retrieve the supporting records.</p>
      </div>
      <button className="btn primary" disabled={busy} onClick={async () => {
        setBusy(true);
        try { await run('platform'); } finally { setBusy(false); }
      }}><Search size={16} />{busy ? 'Investigating…' : 'Investigate signal'}</button>
    </section>
  );
}

function Overview({
  incidents,
  run,
  open,
}: {
  incidents: Incident[];
  run: (x: string) => void;
  open: (x: string) => void;
}) {
  const nav = useNavigate();
  const [sources, setSources] = useState<any[]>([]);
  const retry = useContext(RetryContext);
  useEffect(() => {
    getJson<any>('/api/integrations')
      .then((x) => setSources(x.sources || []))
      .catch(() => {});
  }, [retry]);

  const domain = Object.entries(
    incidents.reduce((a: any, x: any) => ((a[x.failure_domain] = (a[x.failure_domain] || 0) + 1), a), {})
  ).map(([name, value]) => ({ name, value }));

  const active = incidents.filter((x) => x.outcome === 'incident').length;
  const falseAlarms = incidents.filter((x) => x.outcome === 'false_alarm').length;
  const rootCausesIdentified = incidents.filter(
    (x) => x.outcome === 'incident' && x.failure_domain && x.failure_domain !== 'unknown'
  ).length;
  const pendingApprovals = incidents.filter((x) => (x.approval_status || 'PENDING') === 'PENDING').length;
  const approvedCount = incidents.filter((x) => x.approval_status === 'APPROVED').length;
  const rejectedCount = incidents.filter((x) => x.approval_status === 'REJECTED').length;
  const furtherCount = incidents.filter((x) => x.approval_status === 'FURTHER_INVESTIGATION_REQUESTED').length;
  const notExecutedCount = incidents.filter((x) => (x.execution_status || 'NOT_EXECUTED') === 'NOT_EXECUTED').length;

  const avgDuration = incidents.length
    ? incidents.reduce((a, x) => a + (x.duration_seconds || 0), 0) / incidents.length
    : 0;
  const recent = incidents.slice(0, 6);

  return (
    <>
      <PageHead
        title="Overview"
        sub="Investigations, evidence and recommendations awaiting review."
        action={
          <div className="row" style={{ flexWrap: 'wrap' }}>
            <button type="button" className="btn" onClick={() => nav('/approvals')}>
              <ClipboardCheck size={15} /> Approval Gate ({pendingApprovals})
            </button>
            <button type="button" className="btn primary" onClick={() => nav('/scenarios')}>
              <Zap size={15} /> New investigation
            </button>
          </div>
        }
      />

      <PlatformAlert run={run} />
      <div className="grid stats">
        <Stat
          title="Investigated incidents"
          value={incidents.length}
          note="All recorded investigations"
          Icon={Activity}
        />
        <Stat
          title="Active incidents"
          value={active}
          note="Corroborated genuine incidents"
          Icon={Siren}
        />
        <Stat
          title="False alarms"
          value={falseAlarms}
          note="Signals without sustained degradation"
          Icon={ShieldCheck}
        />
        <Stat
          title="Avg. investigation time"
          value={
            incidents.length
              ? avgDuration < 1
                ? `${Math.round(avgDuration * 1000)} ms`
                : `${avgDuration.toFixed(1)} s`
              : '—'
          }
          note="End-to-end LangGraph workflow"
          Icon={BarChart3}
        />
      </div>

      <div className="grid stats">
        <Stat
          title="Root causes identified"
          value={rootCausesIdentified}
          note="Classified to concrete failure domains"
          Icon={Workflow}
        />
        <Stat
          title="Pending approvals"
          value={pendingApprovals}
          note="Awaiting human approval gate decision"
          Icon={ClipboardCheck}
        />
        <Stat
          title="Approved / Rejected"
          value={`${approvedCount} / ${rejectedCount}`}
          note={`${furtherCount} awaiting further investigation`}
          Icon={CheckCircle2}
        />
        <Stat
          title="Remediations not executed"
          value={notExecutedCount}
          note="0 executed · Read-only policy enforced"
          Icon={Lock}
        />
      </div>

      <div className="grid dash-main">
        <div className="card">
          <h3 className="card-title">Investigation activity</h3>
          <div className="card-sub">Confidence scores across recent investigations</div>
          {incidents.length ? (
            <ResponsiveContainer width="100%" height={205}>
              <AreaChart data={[...incidents].reverse().map((x, i) => ({ run: i + 1, confidence: x.confidence }))}>
                <defs>
                  <linearGradient id="blue" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#3b7bd8" stopOpacity={0.16} />
                    <stop offset="100%" stopColor="#3b7bd8" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 4" vertical={false} stroke="#edf0f4" />
                <XAxis dataKey="run" tickLine={false} axisLine={false} tick={{ fontSize: 10 }} />
                <YAxis domain={[0, 100]} tickLine={false} axisLine={false} tick={{ fontSize: 10 }} />
                <Tooltip />
                <Area dataKey="confidence" stroke="#3677d4" fill="url(#blue)" strokeWidth={2} isAnimationActive={false} />
              </AreaChart>
            </ResponsiveContainer>
          ) : (
            <div className="empty">Run a practice scenario to populate investigation activity.</div>
          )}
        </div>

        <div className="card">
          <h3 className="card-title">Failure domains</h3>
          <div className="card-sub">Across investigated incidents</div>
          {domain.length ? (
            <ResponsiveContainer width="100%" height={205}>
              <PieChart>
                <Pie data={domain} dataKey="value" nameKey="name" innerRadius={49} outerRadius={76} paddingAngle={3} isAnimationActive={false}>
                  {domain.map((_, i) => (
                    <Cell
                      key={i}
                      fill={['#316fce', '#69a0e8', '#8bb9ee', '#a7c8ee', '#4a8f9e', '#6fae9a', '#7c85d8'][i % 7]}
                    />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          ) : (
            <div className="empty">No incidents to chart yet.</div>
          )}
        </div>
      </div>

      <div className="grid dash-secondary">
        <div className="card">
          <h3 className="card-title">Severity distribution</h3>
          <div className="card-sub">Investigated incidents by severity</div>
          <div className="row" style={{ flexWrap: 'wrap' }}>
            {['critical', 'high', 'medium', 'low'].map((level) => (
              <span key={level} className="pill">
                {level} · {incidents.filter((x) => x.severity === level).length}
              </span>
            ))}
          </div>
        </div>

        <div className="card">
          <h3 className="card-title">Read-only source connections</h3>
          <div className="card-sub">Active read-only inputs; external execution disabled</div>
          <div className="row" style={{ flexWrap: 'wrap' }}>
            {(sources.length ? sources : [{ name: 'Local incident bundle', configured: true }]).map((x) => (
              <span key={x.name} className={`badge ${x.configured ? 'low' : 'medium'}`}>
                {x.name} · {x.configured ? 'ready' : 'unavailable'}
              </span>
            ))}
          </div>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <h3 className="card-title">Recent investigations & approval status</h3>
        <div className="card-sub">Latest autonomous root-cause diagnoses and human approval gate states</div>
        {recent.length ? (
          <IncidentTable incidents={recent} open={open} />
        ) : (
          <div className="empty">No investigations yet. Start with one of the synthetic bundles below.</div>
        )}
      </div>

      <div id="quick-run" className="card">
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap' }}>
          <div>
            <h3 className="card-title">
              Practice incident bundles <span className="badge demo">DEMO DATA</span>
            </h3>
            <div className="card-sub">
              Synthetic, telemetry-only bundles. The agent discovers root cause without answer keys.
            </div>
          </div>
          <NavLink className="btn" to="/scenarios">
            Custom bundle runner & all scenarios <ChevronLeft size={13} style={{ transform: 'rotate(180deg)' }} />
          </NavLink>
        </div>
        <QuickScenarios run={run} />
      </div>
    </>
  );
}

function IncidentTable({ incidents, open }: { incidents: Incident[]; open: (id: string) => void }) {
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th>Incident</th>
            <th>Detected</th>
            <th>Severity</th>
            <th>Status</th>
            <th>Resource</th>
            <th>Failure domain</th>
            <th>Confidence</th>
            <th>Approval</th>
            <th>Execution</th>
          </tr>
        </thead>
        <tbody>
          {incidents.map((x) => (
            <tr key={x.incident_id} onClick={() => open(x.incident_id)} style={{ cursor: 'pointer' }}>
              <td>
                <a className="link">{x.incident_id}</a>
              </td>
              <td>{new Date(x.created_at).toLocaleString()}</td>
              <td>
                <span className={`badge ${x.severity}`}>{x.severity}</span>
              </td>
              <td>
                <span className={`badge ${x.outcome}`}>{x.outcome.replace('_', ' ')}</span>
              </td>
              <td>{x.component}</td>
              <td>{x.failure_domain.replaceAll('_', ' ')}</td>
              <td>{x.confidence}%</td>
              <td>
                <span className={`badge ${statusBadgeClass(x.approval_status)}`}>
                  {x.approval_status || 'PENDING'}
                </span>
              </td>
              <td>
                <span className="badge demo">{x.execution_status || 'NOT_EXECUTED'}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Explorer({
  incidents,
  query,
  open,
}: {
  incidents: Incident[];
  query: string;
  open: (id: string) => void;
}) {
  const [severity, setSeverity] = useState('all');
  const [domain, setDomain] = useState('all');
  const [approval, setApproval] = useState('all');

  const shown = incidents.filter(
    (x) =>
      (severity === 'all' || x.severity === severity) &&
      (domain === 'all' || x.failure_domain === domain) &&
      (approval === 'all' || (x.approval_status || 'PENDING') === approval) &&
      `${x.incident_id} ${x.component} ${x.failure_domain} ${x.title} ${x.root_cause || ''}`
        .toLowerCase()
        .includes(query.toLowerCase())
  );

  return (
    <>
      <PageHead title="Incident Explorer" sub="Search, filter and inspect investigated incidents and approval states." />
      <div className="filterbar">
        <label className="pill row">
          <Filter size={13} />
        </label>
        <select className="select" value={severity} onChange={(e) => setSeverity(e.target.value)}>
          <option value="all">All severities</option>
          {['critical', 'high', 'medium', 'low'].map((x) => (
            <option key={x} value={x}>
              {x}
            </option>
          ))}
        </select>
        <select className="select" value={domain} onChange={(e) => setDomain(e.target.value)}>
          <option value="all">All failure domains</option>
          {Array.from(new Set(incidents.map((x) => x.failure_domain))).map((x) => (
            <option key={x} value={x}>
              {x.replaceAll('_', ' ')}
            </option>
          ))}
        </select>
        <select className="select" value={approval} onChange={(e) => setApproval(e.target.value)}>
          <option value="all">All approval states</option>
          {['PENDING', 'APPROVED', 'REJECTED', 'FURTHER_INVESTIGATION_REQUESTED'].map((x) => (
            <option key={x} value={x}>
              {x}
            </option>
          ))}
        </select>
        <span className="pill">{shown.length} incidents</span>
      </div>
      <div className="card">
        {shown.length ? (
          <IncidentTable incidents={shown} open={open} />
        ) : (
          <div className="empty">No matching incidents. Run a practice scenario or custom bundle to begin.</div>
        )}
      </div>
    </>
  );
}

function useCurrentResult(result: Result | null, open: (x: string) => void) {
  const { id } = useParams();
  const retry = useContext(RetryContext);
  useEffect(() => {
    if (id && (!result || result.incident_id !== id)) open(id);
  }, [id, retry]);
  return result?.incident_id === id ? result : null;
}

function Detail({ result, open }: { result: Result | null; open: (x: string) => void }) {
  const r = useCurrentResult(result, open);
  const { id } = useParams();
  const nav = useNavigate();
  if (!r) return <div className="empty">{id ? 'Loading incident report…' : 'Choose an incident.'}</div>;
  const d = r.diagnosis;
  const rem = r.remediation;
  const risk = r.risk_assessment;
  const approval = r.approval || { status: 'PENDING' };

  return (
    <>
      <PageHead
        title="Incident diagnosis & approval summary"
        sub={`${r.incident_id} · ${r.data_mode.toUpperCase()} evidence · Checksum ${r.bundle_checksum?.slice(0, 12) || 'n/a'}`}
        action={
          <div className="row" style={{ flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn primary"
              onClick={() => nav(`/approvals?incident=${r.incident_id}`)}
            >
              <ClipboardCheck size={14} /> Human Approval Gate
            </button>
            <a
              className="btn"
              href={`${API}/api/incidents/${r.incident_id}/approval-package?download=1`}
              download={`${r.incident_id}-approval-package.json`}
            >
              <Download size={14} /> Approval JSON
            </a>
            <a
              className="btn"
              href={`${API}/api/incidents/${r.incident_id}/approval-package/markdown?download=1`}
              download={`${r.incident_id}-approval-report.md`}
            >
              <FileText size={14} /> Markdown
            </a>
            <a
              className="btn"
              href={`${API}/api/incidents/${r.incident_id}/trace?download=1`}
              download={`${r.incident_id}-trace.json`}
            >
              <Workflow size={14} /> Trace JSON
            </a>
            <a className="btn" href={`${API}/api/incidents/${r.incident_id}/report`} target="_blank" rel="noreferrer">
              <ExternalLink size={14} /> HTML report
            </a>
          </div>
        }
      />

      <div className="grid detail-grid">
        <div className="stack">
          <div className="card">
            <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap' }}>
              <div className="section-title">{r.detection.symptom}</div>
              <div className="row">
                <span className={`badge ${r.detection.severity}`}>{r.detection.severity}</span>
                <span className={`badge ${statusBadgeClass(approval.status)}`}>{approval.status}</span>
                <span className="badge demo">NOT_EXECUTED</span>
              </div>
            </div>
            <div className="muted">
              {r.detection.outcome.replace('_', ' ')} · {r.detection.classification.replaceAll('_', ' ')} · signal at {r.detection.first_affected_component}
              {r.detection.origin_component && r.detection.outcome === 'incident' ? ` · suspected origin at ${r.detection.origin_component}` : ''}
              {r.deduplication && r.deduplication.duplicate_count > 0
                ? ` · ${r.deduplication.duplicate_count} duplicate alert(s) suppressed`
                : ''}
            </div>
          </div>

          <div className="card">
            <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap' }}>
              <div className="section-title">Root cause diagnosis</div>
              <span className={`badge ${d.confidence_band}`}>
                {d.confidence_score}% · {d.confidence_band} confidence
              </span>
            </div>
            <p style={{ fontSize: 14, lineHeight: 1.65, margin: '0 0 14px' }}>{d.root_cause}</p>
            <details className="signal-evidence">
              <summary>Inspect cited evidence ({d.supporting_evidence_ids?.length || 0})</summary>
              {r.investigation.evidence.filter(e => d.supporting_evidence_ids?.includes(e.evidence_id)).map(e =>
                <div className="evidence" key={e.evidence_id}>
                  <b>{e.evidence_id} · {e.resource_ref}</b> · {e.source_type}
                  <p>{typeof e.excerpt === 'string' ? e.excerpt : JSON.stringify(e.excerpt)}</p>
                </div>)}
            </details>
            <div className="section-title">Causal chain</div>
            {d.causal_chain.map((x: string, i: number) => (
              <div key={i} className="row chain-item" style={{ padding: '6px 0', fontSize: 12, color: '#526074' }}>
                <span className="badge demo">{i + 1}</span>
                <span>{x}</span>
              </div>
            ))}
          </div>

          <div className="card">
            <div className="section-title">Hypotheses evaluated</div>
            {r.investigation.hypotheses.map((h: any) => (
              <div key={h.hypothesis_id} className="evidence">
                <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap' }}>
                  <b style={{ fontSize: 12 }}>{h.statement}</b>
                  <span
                    className={`badge ${
                      h.status === 'supported' ? 'low' : h.status === 'rejected' ? 'high' : 'medium'
                    }`}
                  >
                    {h.status}
                  </span>
                </div>
                <p>{h.rationale}</p>
                <div className="muted">
                  Supporting: {(h.supporting_evidence_ids || []).join(', ') || 'none'} · Contradicting:{' '}
                  {(h.contradicting_evidence_ids || []).join(', ') || 'none'}
                </div>
              </div>
            ))}
          </div>

          {rem && (
            <div className="card">
              <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', marginBottom: 8 }}>
                <div className="section-title" style={{ margin: 0 }}>Recommended remediation (UNEXECUTED)</div>
                <button
                  type="button"
                  className="btn"
                  onClick={() => nav(`/remediations?incident=${r.incident_id}`)}
                >
                  Full remediation & rollback plan
                </button>
              </div>
              <p style={{ fontSize: 13, fontWeight: 600 }}>{rem.action}</p>
              <p className="muted"><b>Targets:</b> {rem.affected_files_or_services.join(', ')}</p>
              <p className="muted"><b>Justification:</b> {rem.justification}</p>
              {rem.proposed_patch && (
                <div className="code-box" style={{ marginTop: 10 }}>
                  <div className="code-label">Proposed patch (NOT APPLIED)</div>
                  <pre className="diff-pre">{rem.proposed_patch}</pre>
                </div>
              )}
            </div>
          )}

          <div className="card">
            <div className="section-title">
              Retrieved evidence <span className="muted">{r.investigation.evidence.length} records</span>
            </div>
            <EvidenceList result={r} />
          </div>
        </div>

        <div className="stack">
          <div className="card">
            <div className="section-title">Confidence assessment</div>
            <div style={{ fontSize: 33, fontWeight: 650, marginBottom: 10 }}>
              {d.confidence_score}
              <span className="muted"> / 100</span>
            </div>
            {d.confidence_reasons.map((x: string, i: number) => (
              <p key={i} className="muted">
                • {x}
              </p>
            ))}
          </div>

          {risk && (
            <div className="card">
              <div className="row" style={{ justifyContent: 'space-between', marginBottom: 8 }}>
                <div className="section-title" style={{ margin: 0 }}>Risk & impact</div>
                <span className={`badge ${riskBadgeClass(risk.risk_level)}`}>{risk.risk_level}</span>
              </div>
              <p className="muted"><b>Probability:</b> {risk.probability}</p>
              <p className="muted"><b>Downtime:</b> {risk.possible_downtime}</p>
              <p className="muted"><b>Data risk:</b> {risk.data_loss_or_integrity_risks}</p>
              <p className="muted"><b>Business impact:</b> {risk.business_impact.join(' ')}</p>
            </div>
          )}

          <div className="card">
            <div className="section-title">Missing evidence & limitations</div>
            {d.missing_information.length ? (
              d.missing_information.map((x: string, i: number) => (
                <p key={i} className="muted">
                  • {x}
                </p>
              ))
            ) : (
              <p className="muted">No material gaps reported.</p>
            )}
          </div>

          <div className="card">
            <div className="section-title">Safety & provenance</div>
            <div className="settings-row">
              <span>Access</span>
              <b>Read only</b>
            </div>
            <div className="settings-row">
              <span>Execution status</span>
              <b>NOT_EXECUTED</b>
            </div>
            <div className="settings-row">
              <span>Approval status</span>
              <span className={`badge ${statusBadgeClass(approval.status)}`}>{approval.status}</span>
            </div>
            <div className="settings-row">
              <span>Source calls</span>
              <b>{r.usage.tool_call_count}</b>
            </div>
            <div className="settings-row">
              <span>Changes applied</span>
              <b>No</b>
            </div>
          </div>

          <div className="card">
            <div className="section-title">AI provider telemetry</div>
            <div className="settings-row">
              <span>Active engine</span>
              <b>{r.usage.provider === 'mock' ? 'Offline rules' : r.usage.provider} ({r.usage.model})</b>
            </div>
            <div className="settings-row">
              <span>Model calls / tokens</span>
              <b>
                {r.usage.model_invocations ?? 0} calls · {(r.usage.prompt_tokens ?? 0) + (r.usage.completion_tokens ?? 0)} tokens
              </b>
            </div>
            <div className="settings-row"><span>Wall time / process CPU</span><b>{r.usage.duration_seconds}s / {r.usage.process_cpu_seconds ?? '—'}s</b></div>
            <div className="settings-row"><span>Peak process memory</span><b>{r.usage.process_peak_rss_mib ?? '—'} MiB</b></div>
            <div className="settings-row"><span>External requests</span><b>{r.usage.external_api_requests ?? '—'}</b></div>
            {(r.usage.provider_errors || []).map((error: string, i: number) => <p key={i} className="muted">{error}</p>)}
            {(r.usage.provider_runs || []).map((pr: any, i: number) => (
              <div key={i} className="settings-row" style={{ alignItems: 'flex-start' }}>
                <span>
                  {pr.provider} ({pr.model})
                </span>
                <span className={`badge ${pr.status === 'ok' ? 'low' : 'high'}`}>
                  {pr.status === 'ok' ? 'analyzed' : 'fallback'}
                </span>
              </div>
            ))}
            {(r.usage.model_attempts || []).map((attempt: any, i: number) => (
              <div key={i} className="settings-row">
                <span>{attempt.provider} · {attempt.phase} · {attempt.reported_model || attempt.model}</span>
                <b>{typeof attempt.status === 'number' ? `HTTP ${attempt.status}` : attempt.status}</b>
              </div>
            ))}
            {(r.usage.provider_runs || [])
              .filter((pr: any) => pr.error && !r.usage.provider_errors?.includes(pr.error))
              .map((pr: any, i: number) => (
                <p key={i} className="muted" style={{ marginTop: 6 }}>
                  • {pr.error}
                </p>
              ))}
          </div>
        </div>
      </div>
    </>
  );
}

function EvidenceList({ result }: { result: Result }) {
  return result.investigation.evidence.length ? (
    <div>
      {result.investigation.evidence.map((e: any) => (
        <div key={e.evidence_id} className="evidence">
          <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap' }}>
            <b style={{ fontSize: 12 }}>{e.evidence_id}</b>
            <div className="row">
              <span className="badge">{e.stage || 'telemetry'}</span>
              <span className={`badge ${e.simulated ? 'demo' : 'low'}`}>
                {e.source_name} · {e.simulated ? 'DEMO' : result.data_mode === 'live' ? 'LIVE' : 'SUBMITTED'}
              </span>
            </div>
          </div>
          <div className="muted">
            {e.resource_ref} · {e.event_timestamp ? new Date(e.event_timestamp).toLocaleString() : 'timestamp unavailable'} ·{' '}
            {e.redaction_status}
          </div>
          <p>{typeof e.excerpt === 'string' ? e.excerpt : JSON.stringify(e.excerpt)}</p>
          <div className="muted">
            Role:{' '}
            {result.diagnosis.contradicting_evidence_ids?.includes(e.evidence_id)
              ? 'contradicting signal'
              : result.diagnosis.supporting_evidence_ids.includes(e.evidence_id)
                ? 'supporting evidence'
                : 'context'}
            {e.prompt_injection_detected ? ' · Prompt injection flagged' : ''}
          </div>
        </div>
      ))}
    </div>
  ) : (
    <div className="empty">No evidence records returned.</div>
  );
}

function getResultForPage(result: Result | null, incidents: Incident[], open: (x: string, targetPath?: string) => void) {
  const { id } = useParams();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const targetId = id || searchParams.get('incident') || (!result && incidents.length ? incidents[0].incident_id : null);
  useEffect(() => {
    if (targetId && (!result || result.incident_id !== targetId)) {
      open(targetId, location.pathname);
    }
  }, [targetId, incidents.length]);
  if (!targetId) return result;
  return result?.incident_id === targetId ? result : null;
}

function Timeline({
  result,
  incidents,
  open,
}: {
  result: Result | null;
  incidents: Incident[];
  open: (x: string, targetPath?: string) => void;
}) {
  const r = getResultForPage(result, incidents, open);
  return (
    <>
      <PageHead
        title="Investigation Timeline"
        sub="Chronological observations, tool retrievals, confidence shifts, and decisions."
        action={
          <select className="select" onChange={(e) => e.target.value && open(e.target.value, '/timeline')} value={r?.incident_id || ''}>
            <option value="">Select incident</option>
            {incidents.map((i) => (
              <option key={i.incident_id} value={i.incident_id}>
                {i.incident_id}
              </option>
            ))}
          </select>
        }
      />
      <div className="card">
        {r ? (
          <div className="trace">
            <h3 className="section-title">Incident events · UTC</h3>
            {(r.approval_package?.incident_timeline || []).map((e: any) => (
              <div className="trace-item" key={e.evidence_id}>
                <h4>{e.resource} · {e.type} <span className="badge">{e.evidence_id}</span></h4>
                <p>{e.timestamp || 'Undated'} · {e.summary}</p>
              </div>
            ))}
            <h3 className="section-title">Investigation activity</h3>
            {r.trace.map((e: any, idx: number) => (
              <div key={idx} className="trace-item">
                <h4>
                  {e.step.replaceAll('_', ' ')} <span className="badge">{e.event_type}</span>
                  {e.confidence_after != null && (
                    <span className="badge demo" style={{ marginLeft: 6 }}>
                      Confidence {e.confidence_before ?? 0}% → {e.confidence_after}%
                    </span>
                  )}
                </h4>
                <p>
                  {new Date(e.timestamp).toLocaleString()} · {e.tool_or_source ? `[${e.tool_or_source}] ` : ''}
                  {e.summary}
                </p>
                {e.evidence_ids?.length > 0 && <p>Evidence: {e.evidence_ids.join(', ')}</p>}
              </div>
            ))}
          </div>
        ) : (
          <div className="empty">Select an incident to view its timeline.</div>
        )}
      </div>
    </>
  );
}

function EvidencePage({
  result,
  incidents,
  open,
}: {
  result: Result | null;
  incidents: Incident[];
  open: (x: string, targetPath?: string) => void;
}) {
  const r = getResultForPage(result, incidents, open);
  const [q, setQ] = useState('');
  const list = (r?.investigation.evidence || []).filter((e: any) =>
    JSON.stringify(e).toLowerCase().includes(q.toLowerCase())
  );

  return (
    <>
      <PageHead
        title="Evidence Explorer"
        sub="Source records are redacted, provenance-tagged, hash-verified, and linked to diagnosis claims."
        action={
          <select className="select" onChange={(e) => e.target.value && open(e.target.value, '/evidence')} value={r?.incident_id || ''}>
            <option value="">Select incident</option>
            {incidents.map((i) => (
              <option key={i.incident_id} value={i.incident_id}>
                {i.incident_id}
              </option>
            ))}
          </select>
        }
      />
      <div className="filterbar">
        <input
          className="input"
          placeholder="Search evidence, IDs, components…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <span className="pill">{list.length} records</span>
      </div>
      <div className="card">
        {r ? (
          <EvidenceList result={{ ...r, investigation: { ...r.investigation, evidence: list } }} />
        ) : (
          <div className="empty">Select an incident to inspect retrieved evidence.</div>
        )}
      </div>
    </>
  );
}

function Dependencies({
  result,
  incidents,
  open,
}: {
  result: Result | null;
  incidents: Incident[];
  open: (x: string, targetPath?: string) => void;
}) {
  const current = getResultForPage(result, incidents, open);
  const rawNodes = current ? current.investigation.dependency_map.nodes : [];
  const graph = current?.investigation.dependency_map;
  const byDepth = new Map<string, number>();
  const rows = new Map<number, number>();
  const origin = graph?.origin || current?.detection.first_affected_component;
  if (origin) byDepth.set(origin, 0);
  for (let i = 0; i < rawNodes.length; i++) {
    for (const { source, target } of graph.edges) {
      if (byDepth.has(source) && !byDepth.has(target)) byDepth.set(target, byDepth.get(source)! + 1);
      if (byDepth.has(target) && !byDepth.has(source)) byDepth.set(source, byDepth.get(target)! - 1);
    }
  }
  const orderedNodes = rawNodes.map((n: any) => {
    const col = byDepth.get(n.id) ?? 0;
    const row = rows.get(col) ?? 0;
    rows.set(col, row + 1);
    return { ...n, col, row };
  });
  const nodes: Node[] = current
    ? orderedNodes.map((x: any, i: number) => ({
        id: x.id,
        position: { x: x.col * 340, y: x.row * 165 },
        sourcePosition: Position.Right,
        targetPosition: Position.Left,
        data: { label: `${x.label}${x.affected ? ' (affected)' : x.role ? ` (${x.role})` : ''}` },
        style: {
          border: `1px solid ${x.affected ? '#e08b77' : '#d4e1f2'}`,
          background: x.affected ? '#fff1ed' : x.role === 'downstream' ? '#fff7e8' : '#f1f6ff',
          padding: 12,
          borderRadius: 8,
          color: x.affected ? '#9b331d' : '#285a9f',
          fontWeight: 600,
          fontSize: 12,
        },
      }))
    : [{ id: 'signal', position: { x: 220, y: 120 }, data: { label: 'Select an investigation' } }];
  const edges: Edge[] = current
    ? (current.investigation.dependency_map.edges || []).map((e: any, i: number) => ({
        id: `e${i}`,
        source: e.source,
        target: e.target,
        label: e.label.length > 24 ? e.label.slice(0, 22) + '…' : e.label,
        ariaLabel: e.label,
        markerEnd: {type: MarkerType.ArrowClosed},
        labelStyle: {fontSize: 12},
        animated: false,
      }))
    : [];

  return (
    <>
      <PageHead
        title="Dependency Map"
        sub="Upstream dependencies, affected services, and downstream blast radius returned by evidence sources."
        action={
          <select
            className="select"
            onChange={(e) => e.target.value && open(e.target.value, '/dependencies')}
            value={current?.incident_id || ''}
          >
            <option value="">Select incident</option>
            {incidents.map((i) => (
              <option key={i.incident_id} value={i.incident_id}>
                {i.incident_id}
              </option>
            ))}
          </select>
        }
      />
      {current ? (
        <div className="callout" style={{ marginBottom: 14 }}>
          <b>Blast radius:</b> {current.investigation.dependency_map.blast_radius}{' '}
          {current.investigation.dependency_map.upstream?.length > 0 && (
            <>Upstream: {current.investigation.dependency_map.upstream.join(', ')}. </>
          )}
          {current.investigation.dependency_map.downstream?.length > 0 && (
            <>Downstream: {current.investigation.dependency_map.downstream.join(', ')}.</>
          )}
        </div>
      ) : null}
      <div className="flowbox">
        <ReactFlow nodesDraggable={false} nodesConnectable={false} key={current?.incident_id || 'empty'} className="light" nodes={nodes} edges={edges} fitView fitViewOptions={{ padding: 0.23 }} minZoom={0.2}>
          <Background color="#e9edf3" gap={18} />
          <Controls />

        </ReactFlow>
      </div>
      {graph && <div className="card" style={{ marginTop: 14 }}>
        <div className="section-title">Dependency evidence</div>
        {graph.edges.map((edge: any, i: number) => <div className="settings-row" key={i}>
          <b>{edge.source} → {edge.target}</b><span>{edge.label}</span><code>{edge.evidence_id}</code>
        </div>)}
        {!graph.edges.length && <p className="muted">No topology records were available for this signal.</p>}
      </div>}
    </>
  );
}

function TracePage({
  result,
  incidents,
  open,
}: {
  result: Result | null;
  incidents: Incident[];
  open: (x: string, targetPath?: string) => void;
}) {
  const r = getResultForPage(result, incidents, open);
  return (
    <>
      <PageHead
        title="Investigation Trace"
        sub="Auditable workflow steps, tool calls, confidence transitions, hypotheses updated, and missing evidence."
        action={
          <div className="row" style={{ flexWrap: 'wrap' }}>
            <select className="select" onChange={(e) => e.target.value && open(e.target.value, '/trace')} value={r?.incident_id || ''}>
              <option value="">Select incident</option>
              {incidents.map((i) => (
                <option key={i.incident_id} value={i.incident_id}>
                  {i.incident_id}
                </option>
              ))}
            </select>
            {r && (
              <a
                className="btn"
                href={`${API}/api/incidents/${r.incident_id}/trace?download=1`}
                download={`${r.incident_id}-trace.json`}
              >
                <Download size={14} /> Export Trace JSON
              </a>
            )}
          </div>
        }
      />
      <div className="card">
        {r ? (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Step</th>
                  <th>Tool / source</th>
                  <th>Operation</th>
                  <th>Decision / result</th>
                  <th>Confidence</th>
                  <th>Evidence refs</th>
                </tr>
              </thead>
              <tbody>
                {r.trace.map((t: any, idx: number) => (
                  <tr key={idx}>
                    <td>{new Date(t.timestamp).toLocaleTimeString()}</td>
                    <td>{t.step}</td>
                    <td>{t.tool_or_source || '—'}</td>
                    <td>{t.operation || '—'}</td>
                    <td style={{ whiteSpace: 'normal', minWidth: 200, maxWidth: 320 }}>{t.summary}</td>
                    <td>
                      {t.confidence_after != null ? `${t.confidence_before ?? 0}% → ${t.confidence_after}%` : '—'}
                    </td>
                    <td style={{ whiteSpace: 'normal', maxWidth: 160 }}>{t.evidence_ids?.join(', ') || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="empty">Select an incident to inspect its trace.</div>
        )}
      </div>
    </>
  );
}

function QuickScenarios({ run }: { run: (x: string) => void }) {
  const [items, setItems] = useState<any[]>([]);
  const retry = useContext(RetryContext);
  useEffect(() => {
    getJson<any[]>('/api/scenarios')
      .then(setItems)
      .catch(() => {});
  }, [retry]);

  return (
    <div className="row" style={{ flexWrap: 'wrap' }}>
      {items.slice(0, 5).map((x) => (
        <button key={x.id} type="button" className="btn" onClick={() => run(x.id)}>
          {x.title.split(' ').slice(0, 4).join(' ')} <Zap size={13} />
        </button>
      ))}
    </div>
  );
}

function ScenarioLab({
  run,
  onRunBundle,
  onRunLive,
}: {
  run: (x: string) => void;
  onRunBundle: (b: Record<string, any>) => Promise<void>;
  onRunLive: (p: {
    target_url?: string;
    raw_logs?: string;
    signal?: { component?: string; title?: string; description?: string };
  }) => Promise<void>;
}) {
  const [items, setItems] = useState<any[]>([]);
  const retry = useContext(RetryContext);
  useEffect(() => {
    getJson<any[]>('/api/scenarios')
      .then(setItems)
      .catch(() => {});
  }, [retry]);

  return (
    <>
      <PageHead
        title="Scenario Lab"
        sub="Analyze any unknown live website/logs in real time, or run telemetry-only synthetic bundles."
      />

      <PlatformAlert run={run} />
      <CustomBundleRunner onRunBundle={onRunBundle} onRunLive={onRunLive} />

      <div className="callout" style={{ marginBottom: 16 }}>
        <b>DEMO DATA · ZERO ANSWER KEYS</b> · Below are 12 practice bundles containing raw alerts, metrics, logs, events, and artifacts only.
      </div>
      <div className="grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(255px, 1fr))' }}>
        {items.map((x) => (
          <div key={x.id} className="card">
            <div className="row" style={{ justifyContent: 'space-between' }}>
              <span className="badge demo">DEMO</span>
              <span className="muted">{(x.failure_domain || '').replaceAll('_', ' ')}</span>
            </div>
            <h3 style={{ fontSize: 14, margin: '13px 0 6px' }}>{x.title}</h3>
            <div className="muted" style={{ marginBottom: 10 }}>
              Component: {x.component}
            </div>
            <div className="row" style={{ flexWrap: 'wrap', marginBottom: 14, gap: 6 }}>
              {x.alerts_count != null && <span className="pill">{x.alerts_count} alerts</span>}
              {x.metrics_count != null && <span className="pill">{x.metrics_count} metrics</span>}
              {x.logs_count != null && <span className="pill">{x.logs_count} logs</span>}
              {x.artifacts_count ? <span className="pill">{x.artifacts_count} artifacts</span> : null}
            </div>
            <button type="button" className="btn primary" onClick={() => run(x.id)}>
              <Zap size={14} /> Investigate bundle
            </button>
          </div>
        ))}
      </div>
    </>
  );
}

function SettingsPage() {
  const [info, setInfo] = useState<any>(null);
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);

  const retry = useContext(RetryContext);
  useEffect(() => {
    getJson('/api/integrations').then(setInfo).catch(() => {});
    getJson<UsageSummary>('/api/usage').then(setUsage).catch(() => {});
    getJson<AuditLogEntry[]>('/api/audit-logs?limit=20').then(setAuditLogs).catch(() => {});
  }, [retry]);

  return (
    <>
      <PageHead
        title="Integrations & Settings"
        sub="Backend-only provider status, read-only connectors, model/token usage telemetry, and security audit logs."
      />
      <div className="grid detail-grid" style={{ marginBottom: 16 }}>
        <div className="card">
          <div className="section-title">Model provider & policy</div>
          <div className="settings-row">
            <span>Selection mode</span>
            <b>{info?.provider_mode || '—'}</b>
          </div>
          <div className="settings-row">
            <span>Active provider</span>
            <b>{info?.provider || 'Loading…'}</b>
          </div>
          <div className="settings-row">
            <span>Configured model</span>
            <b>{info?.model || 'deterministic-local-v2'}</b>
          </div>
          <div className="settings-row">
            <span>Remediation execution</span>
            <span className="badge demo">DISABLED (NOT_EXECUTED)</span>
          </div>
          <div className="settings-row">
            <span>Approval API token guard</span>
            <span className={`badge ${info?.approval_token_required ? 'low' : 'medium'}`}>
              {info?.approval_token_required ? 'Token Enforced' : 'Role-Checked (Demo Mode)'}
            </span>
          </div>

          {info?.ai_providers && (
            <>
              <div className="section-title" style={{ marginTop: 20 }}>
                AI analysis providers
              </div>
              <p className="muted">Configured means a key is present. Check AI provider telemetry in an incident for actual responses and fallback status.</p>
              {info.ai_providers.map((p: any) => (
                <div key={p.key} className="settings-row">
                  <div>
                    <b>{p.name}</b>
                    <div className="muted">{p.model}</div>
                  </div>
                  <span className={`badge ${p.configured ? 'low' : 'medium'}`}>
                    {p.configured ? 'Configured' : 'Unavailable'}
                  </span>
                </div>
              ))}
            </>
          )}

          <div className="section-title" style={{ marginTop: 20 }}>
            Usage declaration totals
          </div>
          <div className="settings-row">
            <span>Total investigations</span>
            <b>{usage?.total_investigations ?? 0}</b>
          </div>
          <div className="settings-row">
            <span>Model invocations</span>
            <b>{usage?.total_model_invocations ?? 0}</b>
          </div>
          <div className="settings-row">
            <span>Prompt / completion tokens</span>
            <b>
              {usage?.total_prompt_tokens ?? 0} / {usage?.total_completion_tokens ?? 0}
            </b>
          </div>
          <div className="settings-row">
            <span>Read-only tool calls</span>
            <b>{usage?.total_tool_calls ?? 0}</b>
          </div>
          <div className="settings-row">
            <span>Remediations executed</span>
            <b>{usage?.remediations_executed ?? 0}</b>
          </div>
        </div>

        <div className="card">
          <div className="section-title">Read-only evidence sources & budgets</div>
          {info?.sources?.map((s: any) => (
            <div key={s.name} className="settings-row">
              <div>
                <b>{s.name}</b>
                <div className="muted">{s.mode}</div>
              </div>
              <span className={`badge ${s.configured ? 'low' : 'medium'}`}>
                {s.configured ? 'Configured' : 'Unavailable'}
              </span>
            </div>
          )) || <div className="empty">Checking backend settings…</div>}
          <div className="section-title" style={{ marginTop: 18 }}>
            Investigation budgets
          </div>
          <div className="settings-row">
            <span>Max tool calls / loops / seconds</span>
            <b>
              {info?.limits?.tool_calls ?? 10} / {info?.limits?.loops ?? 2} / {info?.limits?.seconds ?? 60}s
            </b>
          </div>
        </div>
      </div>

      <div className="card">
        <h3 className="card-title">Security & governance audit log</h3>
        <div className="card-sub">Stored audit trail of investigations, approvals, and blocked execution attempts</div>
        {auditLogs.length ? (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Event</th>
                  <th>Incident</th>
                  <th>Actor</th>
                  <th>Role</th>
                  <th>Execution</th>
                  <th>Summary</th>
                </tr>
              </thead>
              <tbody>
                {auditLogs.map((a) => (
                  <tr key={a.id}>
                    <td>{new Date(a.created_at).toLocaleString()}</td>
                    <td><span className="badge">{a.event_type}</span></td>
                    <td>{a.incident_id || '—'}</td>
                    <td>{a.actor}</td>
                    <td>{a.actor_role}</td>
                    <td><span className="badge demo">{a.execution_status}</span></td>
                    <td style={{ whiteSpace: 'normal', minWidth: 260 }}>{a.summary}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="empty">No audit log entries recorded yet.</div>
        )}
      </div>
    </>
  );
}

export default App;
