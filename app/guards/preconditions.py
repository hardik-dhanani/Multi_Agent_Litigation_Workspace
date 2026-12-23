from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.shared_state import CaseStatus, Document
from app.rag.embedder import AzureOpenAIEmbedder
from app.rag.indexing import IndexingService
from app.rag.vector_store import PgVectorStore


def ensure_documents_exist(db: Session, case_id) -> int:
    count = db.scalar(
        select(func.count()).select_from(Document).where(Document.case_id == case_id)
    ) or 0
    if count == 0:
        status = db.get(CaseStatus, case_id)
        if status:
            status.status = "no_documents"
            status.user_message = "No documents uploaded"
            db.commit()
        raise HTTPException(status_code=400, detail="No documents uploaded")
    return count


def ensure_index_or_build_stub(db: Session, case_id) -> bool:
    status = db.get(CaseStatus, case_id)
    if status and not status.index_built:
        embedder = AzureOpenAIEmbedder(
            model=settings.openai_embedding_model,
            api_key=settings.azure_openai_api_key,
            endpoint=settings.azure_openai_endpoint,
            api_version=settings.openai_api_version,
        )
        vector_store = PgVectorStore()
        IndexingService(embedder, vector_store).build_index(db, case_id)
        status.index_built = True
        status.status = "running"
        db.commit()
    return True
