import { useState } from 'react';
import { Check, Copy, FileCode2 } from 'lucide-react';

export function formatDomain(domain?: string): string {
  if (!domain) return 'unknown';
  return domain.replaceAll('_', ' ');
}

export function formatDuration(seconds?: number): string {
  if (seconds == null || Number.isNaN(seconds)) return '—';
  if (seconds === 0) return '0 ms';
  if (seconds < 1) return `${Math.max(1, Math.round(seconds * 1000))} ms`;
  return `${seconds.toFixed(1)} s`;
}

export function statusBadgeClass(status?: string): string {
  if (status === 'APPROVED') return 'low';
  if (status === 'REJECTED') return 'high';
  if (status === 'FURTHER_INVESTIGATION_REQUESTED') return 'medium';
  return 'demo';
}

export function riskBadgeClass(level?: string): string {
  const low = (level || 'Medium').toLowerCase();
  if (low === 'critical' || low === 'high') return 'high';
  if (low === 'medium') return 'medium';
  return 'low';
}

export function ConfidenceMeter({
  score,
  band,
}: {
  score: number;
  band?: string;
}) {
  const clamped = Math.max(0, Math.min(100, Number(score) || 0));
  const tone = band === 'high' ? 'high-conf' : band === 'low' ? 'low-conf' : 'med-conf';
  return (
    <div className="conf-meter" aria-label={`Confidence ${clamped} out of 100`}>
      <div className="conf-track">
        <div className={`conf-fill ${tone}`} style={{ width: `${clamped}%` }} />
      </div>
    </div>
  );
}

export function DiffViewer({
  patch,
  title = 'Proposed patch preview (NOT APPLIED)',
}: {
  patch: string;
  title?: string;
}) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    if (typeof navigator !== 'undefined' && navigator.clipboard) {
      void navigator.clipboard.writeText(patch);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    }
  };

  const lines = patch.split('\n');

  return (
    <div className="code-box diff-box">
      <div className="code-label" style={{ justifyContent: 'space-between' }}>
        <span className="row" style={{ gap: 6 }}>
          <FileCode2 size={13} />
          <span>{title}</span>
        </span>
        <button type="button" className="copy-btn" onClick={handleCopy} title="Copy patch">
          {copied ? <Check size={12} /> : <Copy size={12} />}
          <span>{copied ? 'Copied' : 'Copy'}</span>
        </button>
      </div>
      <div className="diff-lines" role="region" aria-label={title}>
        {lines.map((line, i) => {
          let cls = 'diff-line';
          if (line.startsWith('+++') || line.startsWith('---')) cls += ' diff-meta';
          else if (line.startsWith('@@')) cls += ' diff-hunk';
          else if (line.startsWith('+')) cls += ' diff-add';
          else if (line.startsWith('-')) cls += ' diff-del';
          return (
            <div key={i} className={cls}>
              <span className="diff-ln">{i + 1}</span>
              <span className="diff-text">{line || ' '}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function ExcerptDisplay({ excerpt }: { excerpt: unknown }) {
  if (typeof excerpt === 'string') {
    return <p className="excerpt-text">{excerpt}</p>;
  }
  if (excerpt && typeof excerpt === 'object' && !Array.isArray(excerpt)) {
    const entries = Object.entries(excerpt as Record<string, unknown>);
    if (entries.length === 0) return <p className="muted">Empty record</p>;
    return (
      <div className="kv-preview">
        {entries.map(([k, v]) => (
          <div key={k} className="kv-preview-row">
            <span className="kv-preview-key">{k}</span>
            <span className="kv-preview-val">
              {typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean'
                ? String(v)
                : JSON.stringify(v)}
            </span>
          </div>
        ))}
      </div>
    );
  }
  return <pre className="excerpt-pre">{JSON.stringify(excerpt, null, 2)}</pre>;
}
