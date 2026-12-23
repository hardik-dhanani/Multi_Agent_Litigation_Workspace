import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.shared_state import DocumentChunk
from app.rag.embedder import Embedder
from app.rag.vector_store import VectorStore


class Retriever:
    def __init__(self, db: Session, embedder: Embedder, vector_store: VectorStore):
        self.db = db
        self.embedder = embedder
        self.vector_store = vector_store

    def retrieve(self, case_id: uuid.UUID, query: str, limit: int = 5) -> list[dict]:
        query_vector = self.embedder.embed([query])[0]
        matches = self.vector_store.search(str(case_id), query_vector, limit)
        if not matches:
            stored_chunks = self.db.scalars(
                select(DocumentChunk).where(DocumentChunk.case_id == case_id)
            ).all()
            if not stored_chunks:
                return []

            vectors = self.embedder.embed([chunk.text for chunk in stored_chunks])
            self.vector_store.build_or_update(
                str(case_id),
                [str(chunk.chunk_id) for chunk in stored_chunks],
                vectors,
            )
            matches = self.vector_store.search(str(case_id), query_vector, limit)
            if not matches:
                return []

        chunk_ids = [uuid.UUID(key) for key, _ in matches]
        chunks = {
            chunk.chunk_id: chunk
            for chunk in self.db.scalars(select(DocumentChunk).where(DocumentChunk.chunk_id.in_(chunk_ids))).all()
        }
        return [
            {
                "doc_id": str(chunk.doc_id),
                "page": chunk.page_number,
                "line_ref": f"L{chunk.line_start}-L{chunk.line_end}" if chunk.line_start and chunk.line_end else None,
                "passage_text": chunk.text,
                "chunk_id": str(chunk.chunk_id),
            }
            for key, _ in matches
            if (chunk := chunks.get(uuid.UUID(key))) is not None
        ]
