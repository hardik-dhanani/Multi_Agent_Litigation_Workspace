import app.models.shared_state as shared_state
from app.models import Base


def test_all_shared_state_tables_are_registered():
    expected = {
        "cases", "case_status", "documents", "document_chunks", "summaries", "entities",
        "evidence_items", "timeline_events", "inconsistencies", "risk_flags",
        "human_review_items", "final_reports", "agent_runs", "agent_execution_logs",
    }
    assert set(Base.metadata.tables) == expected
    assert shared_state.Case.__tablename__ == "cases"
