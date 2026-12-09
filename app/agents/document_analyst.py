import asyncio
import re
import uuid

from sqlalchemy.orm import Session

from app.agents.base import BaseAgent
from app.models.shared_state import Document, DocumentChunk, Entity, Summary


class DocumentAnalystAgent(BaseAgent):
    name = "document_analyst"

    def __init__(self, db: Session):
        self.db = db

    async def run(self, case_id: uuid.UUID, state: dict) -> dict:
        run = self.begin_run(self.db, case_id)
        try:
            await asyncio.sleep(0.05)
            documents = self.db.query(Document).filter(Document.case_id == case_id).all()
            summaries: list[dict] = []

            for document in documents:
                chunks = self.db.query(DocumentChunk).filter(DocumentChunk.doc_id == document.doc_id).all()
                text = "\n".join(chunk.text for chunk in chunks)
                if not text:
                    continue

                summary_text = text[:500].strip()
                self.db.add(Summary(case_id=case_id, doc_id=document.doc_id, summary_text=summary_text))

                entities = self._extract_entities(case_id, document.doc_id, text, chunks)
                for entity in entities:
                    self.db.add(entity)

                summaries.append({"doc_id": str(document.doc_id), "summary": summary_text})

            corpus_text = "\n".join(item["summary"] for item in summaries)
            if corpus_text:
                self.db.add(Summary(case_id=case_id, doc_id=None, summary_text=corpus_text[:1000]))

            self.db.commit()
            artifacts = {"summaries": summaries, "entities": True}
            self.complete_run(self.db, run, artifacts)
            return artifacts
        except Exception as exc:
            self.db.rollback()
            self.fail_run(self.db, run, exc)
            raise

    def _extract_entities(self, case_id, doc_id, text: str, chunks) -> list[Entity]:
        entities: list[Entity] = []
        person_matches = re.findall(r"\b(?:Mr\.|Ms\.|Dr\.)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?", text)
        org_matches = re.findall(r"\b[A-Z][A-Za-z]*(?:\s+[A-Z][A-Za-z]*)*(?:\s+(?:Inc|LLC|Corp|Ltd))\b", text)
        date_matches = re.findall(r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2}|(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4})\b", text)

        for entity_type, values in (("person", person_matches), ("organization", org_matches), ("date", date_matches), ("topic", re.findall(r"\b[A-Z][A-Za-z]{4,}\b", text))):
            for value in values[:20]:
                page_number = next((chunk.page_number for chunk in chunks if value in chunk.text), None)
                entities.append(Entity(case_id=case_id, doc_id=doc_id, entity_type=entity_type,
                                       value=value, original_span=value, page_number=page_number,
                                       normalized_value=value if entity_type != "date" else None))
        return entities
