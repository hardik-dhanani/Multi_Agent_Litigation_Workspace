from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.dependencies import get_db
from app.db.session import SessionLocal
from app.main import app


@pytest.fixture
def db_session() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.rollback()
        db.close()


@pytest.fixture
def client(db_session: Session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


class FakeLLM:
    def __init__(self, uncited: bool = False):
        self.uncited = uncited
        self.calls = 0

    def generate(self, prompt: str) -> str:
        self.calls += 1
        if self.uncited:
            return '[{"claim":"Known fact","passage_text":"uncited"}]'
        return '[{"claim":"Known fact","citation":{"doc_id":"x","page":1,"line_ref":"L1-L2"}}]'


class FakeEmbedder:
    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[float(sum(text.encode("utf-8")) % 100) / 100.0, 1.0] for text in texts]


class InMemoryVectorStore:
    def __init__(self):
        self.vectors: dict[str, list[float]] = {}

    def upsert(self, key: str, vector: list[float]) -> None:
        self.vectors[key] = vector


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def fake_embedder() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture
def in_memory_vector_store() -> InMemoryVectorStore:
    return InMemoryVectorStore()
