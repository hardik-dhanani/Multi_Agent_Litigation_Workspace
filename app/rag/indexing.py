import uuid
from pathlib import Path

from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.models.shared_state import Document, DocumentChunk
from app.rag.chunker import Chunker
from app.rag.embedder import Embedder
from app.rag.vector_store import VectorStore


class IndexingService:
    def __init__(self, embedder: Embedder, vector_store: VectorStore):
        self.embedder = embedder
        self.vector_store = vector_store

    def build_index(self, db: Session, case_id: uuid.UUID) -> int:
        documents = db.query(Document).filter(Document.case_id == case_id).all()
        chunker = Chunker()
        total = 0

        for document in documents:
            if document.status == "failed":
                continue
            text = ""
            page_texts: list[str] = []

            if document.storage_uri:
                path = Path(document.storage_uri)
                if path.exists():
                    data = path.read_bytes()
                    if document.file_name.lower().endswith(".pdf"):
                        try:
                            reader = PdfReader(path)
                            page_texts = [page.extract_text() or "" for page in reader.pages]
                            text = "\n".join(page_texts)
                        except Exception:
                            document.status = "failed"
                            document.error_message = "Corrupted or unparseable PDF"
                            db.commit()
                            continue
                    else:
                        text = data.decode("utf-8", errors="replace")
                        page_texts = [text]

            chunks = chunker.chunk_document(document.doc_id, text, page_texts=page_texts or [text])
            if not chunks:
                continue

            vectors = self.embedder.embed([chunk.text for chunk in chunks])
            chunk_ids = [uuid.uuid4() for _ in chunks]
            keys = [str(chunk_id) for chunk_id in chunk_ids]
            refs = self.vector_store.build_or_update(str(case_id), keys, vectors)

            for chunk, chunk_id, ref in zip(chunks, chunk_ids, refs, strict=True):
                row = DocumentChunk(
                    chunk_id=chunk_id,
                    doc_id=document.doc_id,
                    case_id=case_id,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    line_start=chunk.line_start,
                    line_end=chunk.line_end,
                    char_start=chunk.char_start,
                    char_end=chunk.char_end,
                    text=chunk.text,
                    vector_ref=ref,
                )
                db.add(row)
                total += 1

            document.status = "indexed"

        db.commit()
        return total
