import traceback
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.logging import get_json_logger, log_agent
from app.models.shared_state import AgentExecutionLog, AgentRun


class BaseAgent(ABC):
    name: str

    @abstractmethod
    async def run(self, case_id: uuid.UUID, state: dict) -> dict:
        raise NotImplementedError

    def begin_run(self, db: Session, case_id: uuid.UUID) -> AgentRun:
        run = AgentRun(
            case_id=case_id,
            agent_name=self.name,
            status="running",
            attempt=1,
            started_at=datetime.now(timezone.utc),
        )
        db.add(run)
        db.flush()
        self.log(db, case_id, run.run_id, "INFO", "Agent run started")
        db.commit()
        return run

    def complete_run(self, db: Session, run: AgentRun, artifacts: dict) -> None:
        run.status = "succeeded"
        run.ended_at = datetime.now(timezone.utc)
        run.metrics = {"artifact_keys": sorted(artifacts)}
        self.log(db, run.case_id, run.run_id, "INFO", "Agent run succeeded", run.metrics)
        db.commit()

    def fail_run(self, db: Session, run: AgentRun, exc: Exception) -> None:
        run.status = "failed"
        run.ended_at = datetime.now(timezone.utc)
        run.failure_reason = str(exc)
        run.stack_trace = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        self.log(db, run.case_id, run.run_id, "ERROR", "Agent run failed", {
            "failure_reason": str(exc),
            "stack_trace": run.stack_trace,
        })
        db.commit()

    def log(self, db: Session, case_id: uuid.UUID, run_id: uuid.UUID, level: str, message: str, context: dict | None = None) -> None:
        db.add(AgentExecutionLog(
            run_id=run_id,
            case_id=case_id,
            agent_name=self.name,
            level=level,
            message=message,
            context=context or {},
        ))
        log_agent(get_json_logger("litigation.agents"), str(case_id), self.name, level, message, context=context or {})
