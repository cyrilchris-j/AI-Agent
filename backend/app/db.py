from datetime import datetime, timezone
import json
import os
from typing import Any, Optional
from sqlalchemy import DateTime, Integer, String, Text, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from .models import TraceEvent
from .safety import assert_no_execution_allowed, redact, validate_approval_package_schema

def _normalize_db_url(raw: str) -> str:
    url = (raw or 'sqlite:///./traceroot.db').strip()
    if url.startswith('postgres://'):
        return 'postgresql+psycopg://' + url[len('postgres://'):]
    if url.startswith('postgresql://') and '+psycopg' not in url:
        return 'postgresql+psycopg://' + url[len('postgresql://'):]
    return url


URL = _normalize_db_url(os.getenv('DATABASE_URL', 'sqlite:///./traceroot.db'))
engine = create_engine(
    URL,
    connect_args={'check_same_thread': False} if URL.startswith('sqlite') else {},
    pool_pre_ping=True,
)
Session = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class IncidentRow(Base):
    __tablename__ = 'incidents'
    incident_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    data_mode: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300))
    severity: Mapped[str] = mapped_column(String(30))
    outcome: Mapped[str] = mapped_column(String(30))
    failure_domain: Mapped[str] = mapped_column(String(50))
    component: Mapped[str] = mapped_column(String(200))
    confidence: Mapped[int] = mapped_column(Integer)
    approval_status: Mapped[str] = mapped_column(String(40), default='PENDING')
    reviewer: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    execution_status: Mapped[str] = mapped_column(String(30), default='NOT_EXECUTED')
    result_json: Mapped[str] = mapped_column(Text)


class AuditLogRow(Base):
    __tablename__ = 'audit_logs'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    incident_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    event_type: Mapped[str] = mapped_column(String(60))
    actor: Mapped[str] = mapped_column(String(120))
    actor_role: Mapped[str] = mapped_column(String(60))
    execution_status: Mapped[str] = mapped_column(String(30), default='NOT_EXECUTED')
    summary: Mapped[str] = mapped_column(String(500))
    details_json: Mapped[str] = mapped_column(Text, default='{}')


def init_db() -> None:
    Base.metadata.create_all(engine)
    # Gracefully migrate existing Level 1 SQLite/Postgres tables without losing data
    insp = inspect(engine)
    if 'incidents' in insp.get_table_names():
        existing_cols = {c['name'] for c in insp.get_columns('incidents')}
        migrations = [
            ('approval_status', "VARCHAR(40) NOT NULL DEFAULT 'PENDING'"),
            ('reviewer', 'VARCHAR(120)'),
            ('reviewed_at', 'TIMESTAMP'),
            ('execution_status', "VARCHAR(30) NOT NULL DEFAULT 'NOT_EXECUTED'"),
        ]
        with engine.begin() as conn:
            for col_name, ddl in migrations:
                if col_name not in existing_cols:
                    conn.execute(text(f'ALTER TABLE incidents ADD COLUMN {col_name} {ddl}'))


def log_audit_event(
    event_type: str,
    actor: str,
    actor_role: str,
    summary: str,
    incident_id: Optional[str] = None,
    execution_status: str = 'NOT_EXECUTED',
    details: Optional[dict[str, Any]] = None,
) -> None:
    with Session.begin() as db:
        db.add(
            AuditLogRow(
                incident_id=incident_id,
                event_type=event_type,
                actor=str(redact(actor))[:120],
                actor_role=str(redact(actor_role))[:60],
                execution_status=execution_status,
                summary=str(redact(summary))[:500],
                details_json=json.dumps(redact(details or {}), default=str),
            )
        )


def save_result(result: Any) -> None:
    assert_no_execution_allowed(payload={'execution_status': result.execution_status})
    approval_status = result.approval.status if getattr(result, 'approval', None) else 'PENDING'
    with Session.begin() as db:
        db.add(
            IncidentRow(
                incident_id=result.incident_id,
                data_mode=result.data_mode,
                title=(result.detection.get('symptom') or result.diagnosis.root_cause)[:300],
                severity=result.detection.get('severity', 'unknown'),
                outcome=result.detection.get('outcome', 'uncertain'),
                failure_domain=result.detection.get('classification', 'unknown'),
                component=result.detection.get('first_affected_component', 'unknown'),
                confidence=result.diagnosis.confidence_score,
                approval_status=approval_status,
                reviewer=result.approval.reviewer if getattr(result, 'approval', None) else None,
                reviewed_at=result.approval.timestamp if getattr(result, 'approval', None) else None,
                execution_status='NOT_EXECUTED',
                result_json=result.model_dump_json(),
            )
        )
    log_audit_event(
        event_type='INVESTIGATION_COMPLETED',
        actor='traceroot-agent',
        actor_role='read_only_investigator',
        incident_id=result.incident_id,
        execution_status='NOT_EXECUTED',
        summary=f"Completed read-only investigation ({result.detection.get('outcome')}, {result.detection.get('classification')}, confidence {result.diagnosis.confidence_score}%). Package pending human approval.",
        details={'provider': result.usage.get('provider'), 'tool_calls': result.usage.get('tool_call_count', 0)},
    )


def get_all() -> list[dict[str, Any]]:
    with Session() as db:
        rows = db.query(IncidentRow).order_by(IncidentRow.created_at.desc()).all()
        out = []
        for x in rows:
            payload = json.loads(x.result_json)
            usage = payload.get('usage', {})
            diag = payload.get('diagnosis', {})
            risk = payload.get('risk_assessment') or {}
            rem = payload.get('remediation') or {}
            dedup = payload.get('deduplication') or {}
            app = payload.get('approval') or {'status': x.approval_status}
            out.append({
                'incident_id': x.incident_id,
                'created_at': x.created_at.isoformat(),
                'data_mode': x.data_mode,
                'title': x.title,
                'severity': x.severity,
                'outcome': x.outcome,
                'failure_domain': x.failure_domain,
                'component': x.component,
                'confidence': x.confidence,
                'duration_seconds': usage.get('duration_seconds', 0),
                'root_cause': diag.get('root_cause', ''),
                'approval_status': app.get('status', x.approval_status),
                'reviewer': app.get('reviewer', x.reviewer),
                'reviewed_at': app.get('timestamp') or (x.reviewed_at.isoformat() if x.reviewed_at else None),
                'execution_status': 'NOT_EXECUTED',
                'risk_level': risk.get('risk_level', 'Medium'),
                'recommended_action': rem.get('action', ''),
                'duplicate_alerts_count': dedup.get('duplicate_count', 0),
                'provider': usage.get('provider', 'mock'),
                'model': usage.get('model', 'deterministic-local-v2'),
                'model_invocations': usage.get('model_invocations', 0),
                'prompt_tokens': usage.get('prompt_tokens', 0),
                'completion_tokens': usage.get('completion_tokens', 0),
                'tool_call_count': usage.get('tool_call_count', 0),
                'process_cpu_seconds': usage.get('process_cpu_seconds', 0),
                'external_api_requests': usage.get('external_api_requests', 0),
                'process_peak_rss_mib': usage.get('process_peak_rss_mib') or 0,
            })
        return out


def get_one(incident_id: str) -> Optional[dict[str, Any]]:
    with Session() as db:
        row = db.get(IncidentRow, incident_id)
        return json.loads(row.result_json) if row else None


def record_approval_decision(
    incident_id: str,
    decision: str,
    reviewer: str,
    reviewer_role: str,
    comments: str,
) -> Optional[dict[str, Any]]:
    assert_no_execution_allowed(decision.lower())
    status_map = {
        'APPROVE': 'APPROVED',
        'REJECT': 'REJECTED',
        'REQUEST_FURTHER_INVESTIGATION': 'FURTHER_INVESTIGATION_REQUESTED',
    }
    if decision not in status_map:
        raise ValueError(f'Unsupported approval decision: {decision}')

    new_status = status_map[decision]
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    safe_reviewer = str(redact(reviewer)).strip()[:120]
    safe_comments = str(redact(comments)).strip()[:2000]

    with Session.begin() as db:
        # Compare-and-set keeps concurrent reviewers from overwriting a terminal decision.
        updated = db.query(IncidentRow).filter_by(incident_id=incident_id, approval_status='PENDING').update(
            {'approval_status': new_status}, synchronize_session=False)
        row = db.get(IncidentRow, incident_id)
        if row and not updated:
            raise ValueError('This package has already been reviewed.')
        if not row:
            return None
        data = json.loads(row.result_json)
        decision_rec = {
            'status': new_status,
            'reviewer': safe_reviewer,
            'reviewer_role': reviewer_role,
            'timestamp': now_iso,
            'comments': safe_comments or None,
        }
        data['approval'] = decision_rec
        data['execution_status'] = 'NOT_EXECUTED'
        if data.get('safety'):
            data['safety']['changes_applied'] = False
            data['safety']['execution_status'] = 'NOT_EXECUTED'

        pkg = data.get('approval_package')
        if isinstance(pkg, dict):
            pkg['approval'] = decision_rec
            pkg['execution_status'] = 'NOT_EXECUTED'
            pkg.setdefault('approval_history', []).append({
                **decision_rec,
                'action': decision,
                'execution_status': 'NOT_EXECUTED',
                'note': 'Human decision recorded; remediation NOT executed per read-only policy.',
            })
            validate_approval_package_schema(pkg)

        data.setdefault('trace', []).append(
            TraceEvent(
                timestamp=now,
                event_type='approval_decision',
                step='human_approval_gate',
                summary=f'Human reviewer "{safe_reviewer}" ({reviewer_role}) recorded {new_status}. Remediation execution remains NOT_EXECUTED.',
                tool_or_source='human_approval_gate',
                operation='record_decision',
                metadata={'decision': decision, 'status': new_status, 'execution_status': 'NOT_EXECUTED'},
            ).model_dump(mode='json')
        )

        if pkg:
            pkg['investigation_trace'] = data['trace']
        data['investigation']['timeline'] = data['trace']
        row.approval_status = new_status
        row.reviewer = safe_reviewer
        row.reviewed_at = now
        row.execution_status = 'NOT_EXECUTED'
        row.result_json = json.dumps(data)

    log_audit_event(
        event_type='APPROVAL_DECISION',
        actor=safe_reviewer,
        actor_role=reviewer_role,
        incident_id=incident_id,
        execution_status='NOT_EXECUTED',
        summary=f'{new_status} recorded for {incident_id}; no remediation executed.',
        details={'decision': decision, 'comments': safe_comments},
    )
    return data


def get_audit_logs(limit: int = 100) -> list[dict[str, Any]]:
    with Session() as db:
        rows = db.query(AuditLogRow).order_by(AuditLogRow.id.desc()).limit(limit).all()
        return [
            {
                'id': r.id,
                'created_at': r.created_at.isoformat(),
                'incident_id': r.incident_id,
                'event_type': r.event_type,
                'actor': r.actor,
                'actor_role': r.actor_role,
                'execution_status': r.execution_status,
                'summary': r.summary,
                'details': json.loads(r.details_json or '{}'),
            }
            for r in rows
        ]


def get_usage_summary() -> dict[str, Any]:
    items = get_all()
    by_provider: dict[str, dict[str, Any]] = {}
    total_prompt = 0
    total_completion = 0
    total_invocations = 0
    total_tool_calls = 0

    for item in items:
        prov = item.get('provider', 'mock')
        model = item.get('model', 'deterministic-local-v2')
        key = f'{prov}:{model}'
        bucket = by_provider.setdefault(
            key,
            {
                'provider': prov,
                'model': model,
                'runs': 0,
                'model_invocations': 0,
                'prompt_tokens': 0,
                'completion_tokens': 0,
                'tool_calls': 0,
            },
        )
        bucket['runs'] += 1
        bucket['model_invocations'] += item.get('model_invocations', 0)
        bucket['prompt_tokens'] += item.get('prompt_tokens', 0)
        bucket['completion_tokens'] += item.get('completion_tokens', 0)
        bucket['tool_calls'] += item.get('tool_call_count', 0)

        total_invocations += item.get('model_invocations', 0)
        total_prompt += item.get('prompt_tokens', 0)
        total_completion += item.get('completion_tokens', 0)
        total_tool_calls += item.get('tool_call_count', 0)

    return {
        'total_investigations': len(items),
        'total_duration_seconds': round(sum(x['duration_seconds'] for x in items), 5),
        'total_process_cpu_seconds': round(sum(x['process_cpu_seconds'] for x in items), 5),
        'process_peak_rss_mib': max((x['process_peak_rss_mib'] for x in items), default=0),
        'external_api_requests': sum(x['external_api_requests'] for x in items),
        'total_model_invocations': total_invocations,
        'total_prompt_tokens': total_prompt,
        'total_completion_tokens': total_completion,
        'total_tool_calls': total_tool_calls,
        'remediations_executed': 0,
        'breakdown': list(by_provider.values()),
    }
