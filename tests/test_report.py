import asyncio
import uuid

from sqlalchemy import select

from app.agents.report_coordinator import ReportCoordinatorAgent
from app.api.routes import review_case
from app.api.schemas import InconsistencyResolution, ReviewDecision, ReviewRequest
from app.models.shared_state import (
    AgentRun,
    Case,
    Document,
    EvidenceItem,
    FinalReport,
    HumanReviewItem,
    Inconsistency,
    Summary,
)


def test_report_completeness(db_session):
    case_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    db_session.add(Case(case_id=case_id, title="Phase 5 Case"))
    db_session.add(Document(doc_id=doc_id, case_id=case_id, file_name="valid.txt", size_bytes=20, status="indexed"))
    db_session.flush()
    db_session.add(Summary(case_id=case_id, doc_id=doc_id, summary_text="Case summary text"))
    db_session.add(EvidenceItem(case_id=case_id, doc_id=doc_id, passage_text="Known fact", page_number=1,
                                line_reference="L1-L2", citation={"doc_id": str(doc_id), "page": 1, "line_ref": "L1-L2"}))
    db_session.commit()

    result = asyncio.run(ReportCoordinatorAgent(db_session).run(case_id, {}))
    report = db_session.scalars(select(FinalReport).where(FinalReport.case_id == case_id)).first()

    assert report is not None
    assert set(result["report_json"]) == {
        "case_summary", "timeline", "evidence_table", "key_individuals", "open_questions", "human_review_list"
    }
    assert report.report_json["evidence_table"][0]["citation"]


def test_corrupted_document_report(db_session):
    case_id = uuid.uuid4()
    db_session.add(Case(case_id=case_id))
    db_session.add(Document(case_id=case_id, file_name="broken.pdf", size_bytes=10, status="failed",
                            error_message="Corrupted or unparseable PDF"))
    db_session.commit()

    asyncio.run(ReportCoordinatorAgent(db_session).run(case_id, {}))
    report = db_session.scalars(select(FinalReport).where(FinalReport.case_id == case_id)).first()

    assert report.is_partial is True
    assert report.failure_notes
    assert "broken.pdf" in report.failure_notes


def test_partial_agent_failure_report(db_session):
    case_id = uuid.uuid4()
    db_session.add(Case(case_id=case_id))
    db_session.flush()
    db_session.add(AgentRun(case_id=case_id, agent_name="evidence_retrieval", status="failed",
                            failure_reason="forced failure", stack_trace="trace"))
    db_session.commit()

    asyncio.run(ReportCoordinatorAgent(db_session).run(case_id, {}))
    report = db_session.scalars(select(FinalReport).where(FinalReport.case_id == case_id)).first()

    assert report.is_partial is True
    assert report.failure_notes
    assert "evidence_retrieval" in report.failure_notes
    assert set(report.report_json) >= {"case_summary", "timeline", "evidence_table", "key_individuals", "open_questions", "human_review_list"}


def test_human_review_and_finalization(db_session):
    case_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    db_session.add(Case(case_id=case_id))
    db_session.add(Document(doc_id=doc_id, case_id=case_id, file_name="review.txt", size_bytes=20, status="indexed"))
    db_session.flush()
    review = HumanReviewItem(case_id=case_id, doc_id=doc_id, reason="Review PII", review_status="pending")
    inconsistency = Inconsistency(case_id=case_id, kind="open_question", description="Open question")
    db_session.add_all([review, inconsistency])
    db_session.commit()

    payload = ReviewRequest(
        decisions=[ReviewDecision(review_item_id=review.review_item_id, review_status="accepted",
                                  reviewer="Reviewer 1", reviewer_notes="Approved")],
        inconsistency_resolutions=[InconsistencyResolution(inconsistency_id=inconsistency.inconsistency_id,
                                                           resolved=True, resolution_note="Resolved")],
        case_notes="Final review complete",
        finalize=True,
    )
    response = review_case(case_id, payload, db_session)

    db_session.refresh(review)
    db_session.refresh(inconsistency)
    case = db_session.get(Case, case_id)

    assert response.finalized is True
    assert review.review_status == "accepted"
    assert review.reviewer_notes == "Approved"
    assert inconsistency.resolved is True
    assert case.case_notes == "Final review complete"
    assert case.finalized_at is not None
