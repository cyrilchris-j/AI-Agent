import os, json
from datetime import datetime, timezone
from sqlalchemy import create_engine, String, Text, DateTime
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

URL=os.getenv('DATABASE_URL','sqlite:///./traceroot.db')
engine=create_engine(URL,connect_args={'check_same_thread':False} if URL.startswith('sqlite') else {},pool_pre_ping=True)
Session=sessionmaker(bind=engine,expire_on_commit=False)
class Base(DeclarativeBase): pass
class IncidentRow(Base):
    __tablename__='incidents'
    incident_id: Mapped[str]=mapped_column(String(80),primary_key=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
    data_mode: Mapped[str]=mapped_column(String(20))
    title: Mapped[str]=mapped_column(String(300))
    severity: Mapped[str]=mapped_column(String(30))
    outcome: Mapped[str]=mapped_column(String(30))
    failure_domain: Mapped[str]=mapped_column(String(50))
    component: Mapped[str]=mapped_column(String(200))
    confidence: Mapped[int]=mapped_column()
    result_json: Mapped[str]=mapped_column(Text)
def init_db(): Base.metadata.create_all(engine)
def save_result(result):
    with Session.begin() as db:
        db.merge(IncidentRow(incident_id=result.incident_id,data_mode=result.data_mode,title=result.detection.get('symptom') or result.diagnosis.root_cause,severity=result.detection.get('severity','unknown'),outcome=result.detection.get('outcome','uncertain'),failure_domain=result.detection.get('classification','unknown'),component=result.detection.get('first_affected_component','unknown'),confidence=result.diagnosis.confidence_score,result_json=result.model_dump_json()))
def get_all():
    with Session() as db:
        rows=db.query(IncidentRow).order_by(IncidentRow.created_at.desc()).all()
        return [{'incident_id':x.incident_id,'created_at':x.created_at.isoformat(),'data_mode':x.data_mode,'title':x.title,'severity':x.severity,'outcome':x.outcome,'failure_domain':x.failure_domain,'component':x.component,'confidence':x.confidence,'duration_seconds':json.loads(x.result_json).get('usage',{}).get('duration_seconds',0)} for x in rows]
def get_one(incident_id):
    with Session() as db:
        row=db.get(IncidentRow,incident_id); return json.loads(row.result_json) if row else None
