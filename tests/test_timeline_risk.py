import asyncio
import uuid

from sqlalchemy import select

from app.agents.risk_review import RiskAndReviewAgent
from app.agents.timeline import TimelineAgent
from app.models.shared_state import (
    Case,
    CaseStatus,
    Document,
    Entity,
    HumanReviewItem,
    Inconsistency,
    RiskFlag,
    TimelineEvent,
)


def test_timeline_normalization(db_session):
    case_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    db_session.add(Case(case_id=case_id))
    db_session.add(CaseStatus(case_id=case_id))
    db_session.add(Document(doc_id=doc_id, case_id=case_id, file_name="mixed.txt", size_bytes=100, status="indexed"))
    db_session.flush()

    spans = ("12-03-2024", "12 March 2024", "2024-03-12")
    for span in spans:
        db_session.add(Entity(case_id=case_id, doc_id=doc_id, entity_type="date", value=span,
                              original_span=span, page_number=1))
    db_session.commit()

    asyncio.run(TimelineAgent(db_session).run(case_id, {}))
    events = db_session.scalars(select(TimelineEvent).where(TimelineEvent.case_id == case_id)).all()

    assert len(events) == 3
    assert {str(event.normalized_date) for event in events} == {"2024-03-12"}
    assert {event.original_span for event in events} == set(spans)
    assert {event.original_format for event in events} == {"DD-MM-YYYY", "MonthName", "ISO"}


def test_conflicting_dates(db_session, client):
    case_id = uuid.uuid4()
    doc_a = uuid.uuid4()
    doc_b = uuid.uuid4()
    db_session.add(Case(case_id=case_id))
    db_session.add(CaseStatus(case_id=case_id))
    db_session.add_all([
        Document(doc_id=doc_a, case_id=case_id, file_name="a.txt", size_bytes=100, status="indexed"),
        Document(doc_id=doc_b, case_id=case_id, file_name="b.txt", size_bytes=100, status="indexed"),
    ])
    db_session.flush()

    db_session.add_all([
        Entity(case_id=case_id, doc_id=doc_a, entity_type="date", value="12-03-2024",
               original_span="12-03-2024", page_number=1),
        Entity(case_id=case_id, doc_id=doc_b, entity_type="date", value="2024-03-13",
               original_span="2024-03-13", page_number=1),
    ])
    db_session.commit()

    asyncio.run(TimelineAgent(db_session).run(case_id, {}))

    events = db_session.scalars(select(TimelineEvent).where(TimelineEvent.case_id == case_id)).all()
    conflicts = db_session.scalars(select(Inconsistency).where(Inconsistency.case_id == case_id)).all()
    status = db_session.get(CaseStatus, case_id)

    assert any(event.is_conflict for event in events)
    assert any(row.kind == "date_conflict" for row in conflicts)
    assert status.conflict_detected is True


def test_risk_flagging(db_session):
    case_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    db_session.add(Case(case_id=case_id))
    db_session.add(CaseStatus(case_id=case_id))
    db_session.add(Document(doc_id=doc_id, case_id=case_id, file_name="privileged.txt", size_bytes=150,
                            status="indexed", storage_uri="/tmp/phase4-privileged.txt"))
    db_session.flush()

    import pathlib
    pathlib.Path("/tmp/phase4-privileged.txt").write_text(
        "Attorney-Client Privileged\nSSN 123-45-6789\njane@example.com"
    )
    db_session.commit()

    asyncio.run(RiskAndReviewAgent(db_session).run(case_id, {}))

    risk_flags = db_session.scalars(select(RiskFlag).where(RiskFlag.case_id == case_id)).all()
    reviews = db_session.scalars(select(HumanReviewItem).where(HumanReviewItem.case_id == case_id)).all()

    assert risk_flags
    assert any(flag.risk_type == "privilege" for flag in risk_flags)
    assert any(flag.risk_type == "pii" for flag in risk_flags)
    assert reviews
