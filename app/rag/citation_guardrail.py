from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.models.shared_state import AgentExecutionLog, AgentRun
from app.rag.grounded_generator import GroundedGenerator


class MissingCitationError(RuntimeError):
    pass


class CitationGuardrail:
    def __init__(self, generator: GroundedGenerator):
        self.generator = generator
        self.retries = 0

    def validate(self, items: list[dict]) -> bool:
        if not items:
            return False
        return all(isinstance(item, dict) and item.get("citation") and
                   item["citation"].get("doc_id") and item["citation"].get("page")
                   and item["citation"].get("line_ref") for item in items)

    def generate_with_retry(self, prompt: str, passages: list[dict], db: Session, case_id) -> list[dict]:
        last_items: list[dict] = []
        for attempt in range(settings.citation_retry_count + 1):
            self.retries = attempt
            last_items = self.generator.generate(prompt, passages)
            if self.validate(last_items):
                return last_items

        reason = "Missing citations in grounded generator output"
        run = AgentRun(
            case_id=case_id,
            agent_name="evidence_retrieval",
            status="failed",
            attempt=self.retries,
            started_at=datetime.now(timezone.utc),
            ended_at=datetime.now(timezone.utc),
            failure_reason=reason,
            stack_trace="MissingCitationError: evidence item lacked citation",
        )
        db.add(run)
        db.flush()
        db.add(AgentExecutionLog(
            run_id=run.run_id,
            case_id=case_id,
            agent_name="evidence_retrieval",
            level="ERROR",
            message=reason,
            context={"retry_count": self.retries, "cited_items_required": True},
        ))
        db.commit()
        raise MissingCitationError(reason)
