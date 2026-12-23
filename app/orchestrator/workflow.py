import asyncio
import uuid

from sqlalchemy.orm import Session

from app.agents.document_analyst import DocumentAnalystAgent
from app.agents.evidence_retrieval import EvidenceRetrievalAgent
from app.agents.risk_review import RiskAndReviewAgent
from app.agents.timeline import TimelineAgent
from app.models.shared_state import CaseStatus


class WorkflowOrchestrator:
    def __init__(
        self,
        db: Session,
        evidence_agent: EvidenceRetrievalAgent | None = None,
    ):
        self.db = db
        self.document_agent = DocumentAnalystAgent(db)
        if evidence_agent is None:
            from app.config import settings
            from app.rag.embedder import AzureOpenAIEmbedder
            from app.rag.grounded_generator import AzureOpenAILLMProvider, GroundedGenerator
            from app.rag.retriever import Retriever
            from app.rag.vector_store import PgVectorStore

            evidence_agent = EvidenceRetrievalAgent(
                db,
                Retriever(
                    db,
                    AzureOpenAIEmbedder(
                        model=settings.openai_embedding_model,
                        api_key=settings.azure_openai_api_key,
                        endpoint=settings.azure_openai_endpoint,
                        api_version=settings.openai_api_version,
                    ),
                    PgVectorStore(),
                ),
                GroundedGenerator(
                    AzureOpenAILLMProvider(
                        model=settings.openai_model,
                        api_key=settings.azure_openai_api_key,
                        endpoint=settings.azure_openai_endpoint,
                        api_version=settings.openai_api_version,
                    )
                ),
            )
        self.evidence_agent = evidence_agent

    async def run(self, case_id: uuid.UUID) -> dict:
        state: dict = {}

        stage1 = await asyncio.gather(
            self.document_agent.run(case_id, state),
            self.evidence_agent.run(case_id, state),
            return_exceptions=True,
        )

        for agent_name, result in zip(("document_analyst", "evidence_retrieval"), stage1, strict=True):
            if isinstance(result, Exception):
                state[f"{agent_name}_error"] = str(result)
            else:
                state.update(result)
        self._progress(case_id, 40)

        from app.config import settings

        timeline = TimelineAgent(self.db, gap_threshold_days=settings.timeline_gap_threshold_days)
        risk = RiskAndReviewAgent(self.db)
        stage2 = await asyncio.gather(
            timeline.run(case_id, state),
            risk.run(case_id, state),
            return_exceptions=True,
        )
        for result in stage2:
            if isinstance(result, Exception):
                state["stage2_error"] = str(result)
        self._progress(case_id, 70)

        try:
            from app.agents.report_coordinator import ReportCoordinatorAgent

            state.update(await ReportCoordinatorAgent(self.db).run(case_id, state))
        except Exception as exc:
            state["report_coordinator_error"] = str(exc)
        self._progress(case_id, 100)

        status = self.db.get(CaseStatus, case_id)
        if status:
            status.status = "completed_with_warnings" if "_error" in " ".join(state) else "completed"
            self.db.commit()

        return state

    def _progress(self, case_id: uuid.UUID, percent: int) -> None:
        status = self.db.get(CaseStatus, case_id)
        if status:
            status.progress_percent = percent
            self.db.commit()
