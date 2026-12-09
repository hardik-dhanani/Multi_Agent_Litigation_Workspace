import uuid

from sqlalchemy import select

from app.models.shared_state import Document


def test_happy_upload(client, db_session):
    case = client.post("/cases", json={"title": "Happy Path"})
    assert case.status_code == 200
    case_id = case.json()["case_id"]

    response = client.post(
        f"/cases/{case_id}/documents",
        files=[("files", ("document.txt", b"A clear text document", "text/plain"))],
    )
    assert response.status_code == 200
    assert response.json()["documents"][0]["status"] in ("uploaded", "indexed")


def test_oversized_file(client, db_session):
    case_id = client.post("/cases", json={}).json()["case_id"]
    response = client.post(
        f"/cases/{case_id}/documents",
        files=[("files", ("large.bin", b"x" * (26 * 1024 * 1024), "application/octet-stream"))],
    )
    assert response.status_code == 413


def test_corrupted_document(client, db_session):
    case_id = client.post("/cases", json={}).json()["case_id"]
    response = client.post(
        f"/cases/{case_id}/documents",
        files=[("files", ("broken.pdf", b"not a pdf", "application/pdf"))],
    )
    assert response.status_code == 200
    document = db_session.scalar(
        select(Document).where(Document.case_id == uuid.UUID(case_id)).order_by(Document.uploaded_at.desc())
    )
    assert document.status == "failed"
    assert document.error_message


def test_run_before_upload(client):
    case_id = client.post("/cases", json={}).json()["case_id"]
    response = client.post(f"/cases/{case_id}/run")
    assert response.status_code == 400
    assert response.json() == {"detail": "No documents uploaded"}


def test_empty_corpus_status(client):
    case_id = client.post("/cases", json={}).json()["case_id"]
    status = client.get(f"/cases/{case_id}/status")
    assert status.status_code == 200
    run = client.post(f"/cases/{case_id}/run")
    assert run.status_code == 400
    final_status = client.get(f"/cases/{case_id}/status").json()
    assert final_status["status"] == "no_documents"
    assert final_status["user_message"] == "No documents uploaded"
