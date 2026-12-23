import uuid

import pytest
from sqlalchemy import select

from app.models.shared_state import AgentExecutionLog, AgentRun, Case, Document, DocumentChunk
from app.rag.chunker import Chunker
from app.rag.citation_guardrail import CitationGuardrail, MissingCitationError
from app.rag.grounded_generator import GroundedGenerator
from app.rag.retriever import Retriever
from app.rag.vector_store import PgVectorStore


def test_evidence_citations_present(db_session, fake_llm, fake_embedder):
    case_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    db_session.add(Case(case_id=case_id))
    db_session.flush()
    db_session.add(Document(doc_id=doc_id, case_id=case_id, file_name="rag.txt", size_bytes=100, status="indexed"))
    db_session.flush()

    chunks = Chunker(chunk_size=50, overlap=10).chunk_document(
        doc_id,
        "The known fact occurred on 12 January.\nA second line confirms it.",
        page_texts=["The known fact occurred on 12 January.\nA second line confirms it."],
    )

    persisted = []
    vectors = fake_embedder.embed([chunk.text for chunk in chunks])
    store = PgVectorStore()
    keys = [str(uuid.uuid4()) for _ in chunks]
    store.build_or_update(str(case_id), keys, vectors)

    for chunk, key in zip(chunks, keys, strict=True):
        row = DocumentChunk(
            chunk_id=uuid.UUID(key),
            doc_id=doc_id,
            case_id=case_id,
            chunk_index=chunk.chunk_index,
            page_number=chunk.page_number,
            line_start=chunk.line_start,
            line_end=chunk.line_end,
            char_start=chunk.char_start,
            char_end=chunk.char_end,
            text=chunk.text,
            vector_ref=key,
        )
        db_session.add(row)
        persisted.append(row)
    db_session.commit()

    retriever = Retriever(db_session, fake_embedder, store)
    passages = retriever.retrieve(case_id, "known fact", limit=2)

    assert passages
    assert all(p["doc_id"] == str(doc_id) for p in passages)
    assert all(p["page"] is not None for p in passages)
    assert all(p["line_ref"] for p in passages)
    assert all(p["passage_text"] for p in passages)


def test_retriever_rebuilds_empty_vector_index_from_stored_chunks(db_session, fake_embedder):
    case_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    chunk_id = uuid.uuid4()
    db_session.add(Case(case_id=case_id))
    db_session.flush()
    db_session.add(
        Document(
            doc_id=doc_id,
            case_id=case_id,
            file_name="reindex.txt",
            size_bytes=20,
            status="indexed",
        )
    )
    db_session.add(
        DocumentChunk(
            chunk_id=chunk_id,
            doc_id=doc_id,
            case_id=case_id,
            chunk_index=0,
            page_number=1,
            line_start=1,
            line_end=1,
            char_start=0,
            char_end=20,
            text="A stored source passage.",
            vector_ref=str(chunk_id),
        )
    )
    db_session.commit()

    passages = Retriever(db_session, fake_embedder, PgVectorStore()).retrieve(
        case_id, "stored source", limit=1
    )

    assert len(passages) == 1
    assert passages[0]["chunk_id"] == str(chunk_id)
    assert passages[0]["doc_id"] == str(doc_id)


def test_missing_citations_guardrail_retries_then_fails(db_session, fake_llm):
    fake_llm.uncited = True
    case_id = uuid.uuid4()
    db_session.add(Case(case_id=case_id))
    db_session.flush()

    guardrail = CitationGuardrail(GroundedGenerator(fake_llm))

    with pytest.raises(MissingCitationError):
        guardrail.generate_with_retry(
            "Return known fact",
            [{"doc_id": str(uuid.uuid4()), "page": 1, "line_ref": "L1-L2", "passage_text": "fact"}],
            db_session,
            case_id,
        )

    assert guardrail.retries == 2
    assert fake_llm.calls == 3

    run = db_session.scalars(select(AgentRun).where(AgentRun.case_id == case_id)).first()
    log = db_session.scalars(select(AgentExecutionLog).where(AgentExecutionLog.case_id == case_id)).first()
    assert run is not None
    assert run.status == "failed"
    assert run.failure_reason
    assert log is not None
    assert log.level == "ERROR"


def test_grounded_generator_adds_citation_from_matched_chunk(fake_llm):
    passage = {
        "doc_id": str(uuid.uuid4()),
        "page": 2,
        "line_ref": "L4-L6",
        "passage_text": "The delivery occurred on 01-03-2024.",
        "chunk_id": str(uuid.uuid4()),
    }
    fake_llm.generate = lambda prompt: (
        '[{"claim":"Delivery occurred","chunk_id":"'
        + passage["chunk_id"]
        + '"}]'
    )

    items = GroundedGenerator(fake_llm).generate("Produce evidence.", [passage])

    assert items[0]["citation"] == {
        "doc_id": passage["doc_id"],
        "page": passage["page"],
        "line_ref": passage["line_ref"],
    }
