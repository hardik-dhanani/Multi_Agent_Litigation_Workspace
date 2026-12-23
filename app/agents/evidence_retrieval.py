import asyncio
import uuid

from sqlalchemy.orm import Session

from app.agents.base import BaseAgent
from app.models.shared_state import EvidenceItem
from app.rag.citation_guardrail import CitationGuardrail


class EvidenceRetrievalAgent(BaseAgent):
    name = "evidence_retrieval"

    def __init__(self, db: Session, retriever, generator):
        self.db = db
        self.retriever = retriever
        self.guardrail = CitationGuardrail(generator)

    async def run(self, case_id: uuid.UUID, state: dict) -> dict:
        run = self.begin_run(self.db, case_id)
        try:
            await asyncio.sleep(0.05)
            passages = self.retriever.retrieve(case_id, "What are the key litigation facts?", limit=10)
            if not passages:
                raise RuntimeError(
                    "No indexed passages were retrieved; verify the document chunks and vector index"
                )
            items = self.guardrail.generate_with_retry(
                "Produce key factual evidence items.", passages, self.db, case_id
            )

            for item in items:
                citation = item["citation"]
                doc_id = uuid.UUID(str(citation["doc_id"]))
                self.db.add(EvidenceItem(
                    case_id=case_id,
                    doc_id=doc_id,
                    chunk_id=uuid.UUID(item["chunk_id"]) if item.get("chunk_id") else None,
                    claim=item.get("claim"),
                    passage_text=item.get("passage_text", ""),
                    page_number=citation["page"],
                    line_reference=citation["line_ref"],
                    citation=citation,
                ))

            self.db.commit()
            artifacts = {"evidence": items}
            self.complete_run(self.db, run, artifacts)
            return artifacts
        except Exception as exc:
            self.db.rollback()
            self.fail_run(self.db, run, exc)
            raise
