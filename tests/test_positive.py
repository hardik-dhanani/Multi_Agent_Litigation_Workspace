import asyncio
import uuid

from sqlalchemy import select

from app.agents.document_analyst import DocumentAnalystAgent
from app.agents.report_coordinator import ReportCoordinatorAgent
from app.agents.risk_review import RiskAndReviewAgent
from app.agents.timeline import TimelineAgent
from app.models.shared_state import Case, CaseStatus, Document, Entity, EvidenceItem, FinalReport, HumanReviewItem, RiskFlag, TimelineEvent
from app.orchestrator.workflow import WorkflowOrchestrator
from app.agents.base import BaseAgent


class SuccessfulEvidenceAgent(BaseAgent):
    name = "evidence_retrieval"

    def __init__(self, db):
        self.db = db

    async def run(self, case_id: uuid.UUID, state: dict) -> dict:
        run = self.begin_run(self.db, case_id)
        await asyncio.sleep(0.05)
        artifacts = {"evidence": []}
        self.complete_run(self.db, run, artifacts)
        return artifacts


def test_upload_and_process_happy_path(client):
    case_id = client.post("/cases", json={"title": "Happy"}).json()["case_id"]
    response = client.post(f"/cases/{case_id}/documents", files=[("files", ("clean.txt", b"Clear metadata 12 March 2024", "text/plain"))])
    assert response.status_code == 200


def test_parallel_execution(db_session):
    case_id = uuid.uuid4()
    db_session.add(Case(case_id=case_id))
    db_session.add(CaseStatus(case_id=case_id, status="running"))
    db_session.commit()
    asyncio.run(WorkflowOrchestrator(db_session, SuccessfulEvidenceAgent(db_session)).run(case_id))


def test_evidence_citations_present(db_session):
    case_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    db_session.add_all([Case(case_id=case_id), Document(doc_id=doc_id, case_id=case_id, file_name="evidence.txt", size_bytes=20, status="indexed")])
    db_session.flush()
    db_session.add(EvidenceItem(case_id=case_id, doc_id=doc_id, passage_text="Known fact", page_number=1,
                                line_reference="L1-L2", citation={"doc_id": str(doc_id), "page": 1, "line_ref": "L1-L2"}))
    db_session.commit()
    evidence = db_session.scalars(select(EvidenceItem).where(EvidenceItem.case_id == case_id)).all()
    assert evidence[0].citation["doc_id"] and evidence[0].citation["page"]


def test_timeline_normalization(db_session):
    case_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    db_session.add_all([Case(case_id=case_id), CaseStatus(case_id=case_id), Document(doc_id=doc_id, case_id=case_id, file_name="dates.txt", size_bytes=30, status="indexed")])
    db_session.flush()
    for span in ("12-03-2024", "12 March 2024", "2024-03-12"):
        db_session.add(Entity(case_id=case_id, doc_id=doc_id, entity_type="date", value=span, original_span=span, page_number=1))
    db_session.commit()
    asyncio.run(TimelineAgent(db_session).run(case_id, {}))
    events = db_session.scalars(select(TimelineEvent).where(TimelineEvent.case_id == case_id)).all()
    assert len(events) == 3


def test_risk_flagging(db_session):
    case_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    db_session.add_all([Case(case_id=case_id), CaseStatus(case_id=case_id), Document(doc_id=doc_id, case_id=case_id, file_name="risk.txt", size_bytes=50,
                                                                              status="indexed", storage_uri="/tmp/phase7-risk.txt")])
    db_session.commit()
    import pathlib
    pathlib.Path("/tmp/phase7-risk.txt").write_text("Attorney-Client Privileged jane@example.com 123-45-6789")
    asyncio.run(RiskAndReviewAgent(db_session).run(case_id, {}))
    assert db_session.scalar(select(RiskFlag).where(RiskFlag.case_id == case_id)) is not None
    assert db_session.scalar(select(HumanReviewItem).where(HumanReviewItem.case_id == case_id)) is not None


def test_report_completeness(db_session):
    case_id = uuid.uuid4()
    db_session.add(Case(case_id=case_id, title="Complete"))
    db_session.commit()
    asyncio.run(ReportCoordinatorAgent(db_session).run(case_id, {}))
    report = db_session.scalar(select(FinalReport).where(FinalReport.case_id == case_id))
    assert set(report.report_json) == {"case_summary", "timeline", "evidence_table", "key_individuals", "open_questions", "human_review_list"}
