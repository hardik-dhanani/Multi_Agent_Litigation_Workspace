import asyncio
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.base import BaseAgent
from app.models.shared_state import (
    AgentRun,
    Case,
    Document,
    Entity,
    EvidenceItem,
    FinalReport,
    HumanReviewItem,
    Inconsistency,
    RiskFlag,
    Summary,
    TimelineEvent,
)


class ReportCoordinatorAgent(BaseAgent):
    name = "report_coordinator"

    def __init__(self, db: Session):
        self.db = db

    async def run(self, case_id: uuid.UUID, state: dict) -> dict:
        run = self.begin_run(self.db, case_id)
        try:
            await asyncio.sleep(0.01)
            report_json = self._resolve_and_aggregate(case_id)
            report_markdown = self._to_markdown(report_json)

            failed_documents = self.db.scalars(
                select(Document).where(Document.case_id == case_id, Document.status == "failed")
            ).all()
            failed_agents = self.db.scalars(
                select(AgentRun).where(AgentRun.case_id == case_id, AgentRun.status == "failed")
            ).all()

            failures = []
            failures.extend(f"Missing document: {document.file_name} ({document.error_message or 'failed'})" for document in failed_documents)
            failures.extend(f"Failed agent: {agent.agent_name}" for agent in failed_agents)
            failure_notes = "; ".join(failures) if failures else None

            latest_version = self.db.scalar(
                select(FinalReport.version)
                .where(FinalReport.case_id == case_id)
                .order_by(FinalReport.version.desc())
                .limit(1)
            ) or 0

            final_report = FinalReport(
                case_id=case_id,
                version=latest_version + 1,
                is_partial=bool(failures),
                failure_notes=failure_notes,
                report_json=report_json,
                report_markdown=report_markdown,
            )
            self.db.add(final_report)
            self.db.commit()

            artifacts = {"report_json": report_json, "report_markdown": report_markdown,
                         "is_partial": final_report.is_partial, "failure_notes": failure_notes}
            self.complete_run(self.db, run, artifacts)
            return artifacts
        except Exception as exc:
            self.db.rollback()
            self.fail_run(self.db, run, exc)
            raise

    def _resolve_and_aggregate(self, case_id: uuid.UUID) -> dict:
        summaries = self.db.scalars(select(Summary).where(Summary.case_id == case_id)).all()
        entities = self.db.scalars(select(Entity).where(Entity.case_id == case_id)).all()
        timeline = self.db.scalars(select(TimelineEvent).where(TimelineEvent.case_id == case_id).order_by(TimelineEvent.normalized_date)).all()
        evidence = self.db.scalars(select(EvidenceItem).where(EvidenceItem.case_id == case_id)).all()
        risks = self.db.scalars(select(RiskFlag).where(RiskFlag.case_id == case_id)).all()
        inconsistencies = self.db.scalars(select(Inconsistency).where(Inconsistency.case_id == case_id)).all()
        reviews = self.db.scalars(select(HumanReviewItem).where(HumanReviewItem.case_id == case_id)).all()

        # Simple inconsistency rule: duplicate entity name variants resolve as the same normalized entity.
        people: dict[str, list[Entity]] = {}
        for entity in entities:
            if entity.entity_type == "person":
                people.setdefault(" ".join(entity.value.lower().split()), []).append(entity)

        for variants in people.values():
            if len(variants) > 1:
                existing = next((item for item in inconsistencies if item.kind == "entity_variant" and item.description.endswith(variants[0].value)), None)
                if existing:
                    existing.resolved = True
                    existing.resolution_note = "Resolved duplicate person name variants by normalized lowercase name."

        open_questions = []
        for item in inconsistencies:
            if item.resolved:
                continue
            open_questions.append({
                "kind": item.kind,
                "description": item.description,
                "resolution_note": item.resolution_note,
            })

        open_questions.extend(
            {"kind": "open_question", "description": risk.reason, "resolution_note": None}
            for risk in risks if risk.risk_type in ("privilege", "confidentiality")
        )

        case = self.db.get(Case, case_id)
        return {
            "case_summary": {
                "title": case.title if case else None,
                "summaries": [item.summary_text for item in summaries],
            },
            "timeline": [
                {
                    "event_key": item.event_key,
                    "description": item.description,
                    "normalized_date": str(item.normalized_date) if item.normalized_date else None,
                    "original_span": item.original_span,
                    "is_conflict": item.is_conflict,
                    "is_gap_marker": item.is_gap_marker,
                } for item in timeline
            ],
            "evidence_table": [
                {
                    "claim": item.claim,
                    "passage_text": item.passage_text,
                    "citation": item.citation,
                    "doc_id": str(item.doc_id),
                    "page": item.page_number,
                    "line_reference": item.line_reference,
                } for item in evidence
            ],
            "key_individuals": [
                {"value": item.value, "normalized_value": item.normalized_value,
                 "original_span": item.original_span, "doc_id": str(item.doc_id) if item.doc_id else None}
                for item in entities if item.entity_type == "person"
            ],
            "open_questions": open_questions,
            "human_review_list": [
                {
                    "review_item_id": str(item.review_item_id),
                    "doc_id": str(item.doc_id) if item.doc_id else None,
                    "reason": item.reason,
                    "review_status": item.review_status,
                } for item in reviews
            ],
        }

    @staticmethod
    def _to_markdown(report: dict) -> str:
        lines = ["# Final Review Package", "", "## case_summary", str(report["case_summary"]), "",
                 "## timeline", str(report["timeline"]), "", "## evidence_table", str(report["evidence_table"]), "",
                 "## key_individuals", str(report["key_individuals"]), "", "## open_questions", str(report["open_questions"]), "",
                 "## human_review_list", str(report["human_review_list"])]
        return "\n".join(lines)
