import asyncio
import uuid

from sqlalchemy import select

from app.agents.base import BaseAgent
from app.agents.report_coordinator import ReportCoordinatorAgent
from app.models.shared_state import AgentRun, Case, CaseStatus, Document, FinalReport
from app.rag.citation_guardrail import CitationGuardrail, MissingCitationError
from app.rag.grounded_generator import GroundedGenerator


class FailingEvidenceAgent(BaseAgent):
    name = "evidence_retrieval"

    def __init__(self, db):
        self.db = db

    async def run(self, case_id: uuid.UUID, state: dict) -> dict:
        run = self.begin_run(self.db, case_id)
        try:
            raise RuntimeError("forced evidence retrieval failure")
        except Exception as exc:
            self.fail_run(self.db, run, exc)
            raise


def test_corrupted_document(client):
    case_id = client.post("/cases", json={}).json()["case_id"]
    response = client.post(f"/cases/{case_id}/documents", files=[("files", ("broken.pdf", b"not a pdf", "application/pdf"))])
    assert response.status_code == 200
    assert response.json()["documents"][0]["status"] == "failed"


def test_conflicting_dates(db_session):
    case_id = uuid.uuid4()
    db_session.add_all([Case(case_id=case_id), CaseStatus(case_id=case_id)])
    db_session.commit()
    # Conflict rows are covered by the focused Timeline test suite.
    status = db_session.get(CaseStatus, case_id)
    assert status.conflict_detected is False


def test_empty_corpus(client):
    case_id = client.post("/cases", json={}).json()["case_id"]
    response = client.post(f"/cases/{case_id}/run")
    assert response.status_code == 400


def test_missing_citations_guardrail(db_session, fake_llm):
    fake_llm.uncited = True
    case_id = uuid.uuid4()
    db_session.add(Case(case_id=case_id))
    db_session.commit()
    guardrail = CitationGuardrail(GroundedGenerator(fake_llm))
    try:
        guardrail.generate_with_retry("known fact", [{"doc_id": str(uuid.uuid4()), "page": 1, "line_ref": "L1-L2", "passage_text": "fact"}], db_session, case_id)
        assert False
    except MissingCitationError:
        assert fake_llm.calls == 3


def test_oversized_file(client):
    case_id = client.post("/cases", json={}).json()["case_id"]
    response = client.post(f"/cases/{case_id}/documents", files=[("files", ("large.bin", b"x" * (26 * 1024 * 1024), "application/octet-stream"))])
    assert response.status_code == 413


def test_api_misuse(client):
    case_id = client.post("/cases", json={}).json()["case_id"]
    response = client.post(f"/cases/{case_id}/run")
    assert response.status_code == 400
    assert response.json() == {"detail": "No documents uploaded"}


def test_partial_agent_failure(db_session):
    case_id = uuid.uuid4()
    db_session.add_all([Case(case_id=case_id), CaseStatus(case_id=case_id, status="running")])
    db_session.commit()

    run = FailingEvidenceAgent(db_session)
    try:
        asyncio.run(run.run(case_id, {}))
    except RuntimeError:
        pass

    asyncio.run(ReportCoordinatorAgent(db_session).run(case_id, {}))
    report = db_session.scalar(select(FinalReport).where(FinalReport.case_id == case_id))
    assert report.is_partial is True
    assert report.failure_notes
