import asyncio
import uuid

from sqlalchemy import select

from app.agents.base import BaseAgent
from app.models.shared_state import AgentExecutionLog, AgentRun, Case, CaseStatus
from app.orchestrator.workflow import WorkflowOrchestrator


class ConcurrentEvidenceAgent(BaseAgent):
    name = "evidence_retrieval"

    def __init__(self, db):
        self.db = db

    async def run(self, case_id: uuid.UUID, state: dict) -> dict:
        run = self.begin_run(self.db, case_id)
        await asyncio.sleep(0.05)
        artifacts = {"evidence": []}
        self.complete_run(self.db, run, artifacts)
        return artifacts


def test_observability_get_endpoints(client, db_session):
    case_id = client.post("/cases", json={"title": "Observability"}).json()["case_id"]

    status = client.get(f"/cases/{case_id}/status")
    timeline = client.get(f"/cases/{case_id}/timeline")
    report = client.get(f"/cases/{case_id}/report")
    markdown = client.get(f"/cases/{case_id}/report?format=markdown")
    logs = client.get(f"/cases/{case_id}/logs?page=1&page_size=10")
    ui = client.get("/ui")

    assert status.status_code == 200
    assert "overall_status" in status.json()
    assert timeline.status_code == 200
    assert report.status_code == 200
    assert markdown.status_code == 200
    assert logs.status_code == 200
    assert logs.json()["page"] == 1
    assert ui.status_code == 200
    assert "Create Case" in ui.text
    assert "Upload Documents" in ui.text
    assert "Run Workflow" in ui.text
    assert "Human Review" in ui.text
    assert "Conflict detected" in ui.text


def test_ui_normalizes_agent_name_for_timeline_status(client):
    ui = client.get("/ui")

    assert ui.status_code == 200
    assert ".replace('_agent','')" in ui.text


def test_ui_resets_case_scoped_state_when_creating_case(client):
    ui = client.get("/ui")

    assert ui.status_code == 200
    assert "function resetCaseView(caseId)" in ui.text
    assert "apiStatus=null;apiReport=null;apiLogs=[];apiHumanReviews=[];apiEvidence=[];apiTimeline=[];docs=[]" in ui.text
    assert "document.querySelectorAll('.agentcard .status')" in ui.text
    assert "resetCaseView(apiCaseId)" in ui.text
    assert "if(caseId!==apiCaseId)return" in ui.text


def test_status_reports_stage1_agents_running_concurrently(db_session):
    case_id = uuid.uuid4()
    db_session.add(Case(case_id=case_id))
    db_session.flush()
    db_session.add(CaseStatus(case_id=case_id, status="running"))
    db_session.commit()

    workflow = WorkflowOrchestrator(db_session, ConcurrentEvidenceAgent(db_session))
    asyncio.run(workflow.run(case_id))

    runs = db_session.scalars(
        select(AgentRun).where(
            AgentRun.case_id == case_id,
            AgentRun.agent_name.in_(["document_analyst", "evidence_retrieval"]),
        )
    ).all()

    assert len(runs) == 2
    assert any(run.started_at <= run.ended_at for run in runs)
    assert max(run.started_at for run in runs) < min(run.ended_at for run in runs)


def test_logs_filter_and_stack_trace(db_session, client):
    case_id = uuid.uuid4()
    db_session.add(Case(case_id=case_id))
    db_session.flush()
    run = AgentRun(case_id=case_id, agent_name="evidence_retrieval", status="failed",
                   stack_trace="Full stack trace")
    db_session.add(run)
    db_session.flush()
    db_session.add(AgentExecutionLog(run_id=run.run_id, case_id=case_id,
                                     agent_name="evidence_retrieval", level="ERROR",
                                     message="Failure", context={}))
    db_session.commit()

    response = client.get(f"/cases/{case_id}/logs?agent_name=evidence_retrieval&level=ERROR")

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["stack_trace"] == "Full stack trace"
