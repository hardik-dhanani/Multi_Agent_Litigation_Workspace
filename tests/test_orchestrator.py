import asyncio
import uuid

from app.agents.base import BaseAgent
from app.models.shared_state import AgentRun, Case, CaseStatus
from app.orchestrator.workflow import WorkflowOrchestrator


class SuccessfulEvidenceAgent(BaseAgent):
    name = "evidence_retrieval"

    def __init__(self, db):
        self.db = db

    async def run(self, case_id: uuid.UUID, state: dict) -> dict:
        import asyncio
        run = self.begin_run(self.db, case_id)
        await asyncio.sleep(0.05)
        artifacts = {"evidence": []}
        self.complete_run(self.db, run, artifacts)
        return artifacts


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


def test_parallel_execution(db_session):
    case_id = uuid.uuid4()
    db_session.add(Case(case_id=case_id))
    db_session.flush()
    db_session.add(CaseStatus(case_id=case_id, status="running"))
    db_session.commit()

    workflow = WorkflowOrchestrator(db_session, SuccessfulEvidenceAgent(db_session))
    asyncio.run(workflow.run(case_id))

    rows = db_session.query(AgentRun).filter(
        AgentRun.case_id == case_id,
        AgentRun.agent_name.in_(["document_analyst", "evidence_retrieval"]),
    ).all()

    assert len(rows) == 2
    starts = [row.started_at for row in rows]
    ends = [row.ended_at for row in rows]
    assert max(starts) < min(ends)


def test_partial_agent_failure(db_session):
    case_id = uuid.uuid4()
    db_session.add(Case(case_id=case_id))
    db_session.flush()
    db_session.add(CaseStatus(case_id=case_id, status="running"))
    db_session.commit()

    workflow = WorkflowOrchestrator(db_session, FailingEvidenceAgent(db_session))
    asyncio.run(workflow.run(case_id))

    analyst = db_session.query(AgentRun).filter_by(
        case_id=case_id, agent_name="document_analyst"
    ).first()
    evidence = db_session.query(AgentRun).filter_by(
        case_id=case_id, agent_name="evidence_retrieval"
    ).first()
    status = db_session.get(CaseStatus, case_id)

    assert analyst.status == "succeeded"
    assert evidence.status == "failed"
    assert evidence.stack_trace
    assert status.status == "completed_with_warnings"
