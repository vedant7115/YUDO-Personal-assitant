"""Uploads answer 202 'pending' at once; processing runs as a background task."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import main
from middleware.auth import get_current_user
from routers import documents as documents_router
from services import document_ingestion
from services.rate_limit import limiter

USER = SimpleNamespace(id="22222222-2222-2222-2222-222222222222", user_metadata={})
AUTH = {"Authorization": "Bearer " + "y" * 40}


@pytest.fixture
def client(monkeypatch):
    main.app.dependency_overrides[get_current_user] = lambda: USER
    limiter.reset()
    monkeypatch.setattr(documents_router.limits, "check_upload", lambda user_id, size: None)
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def test_upload_returns_pending_and_schedules_processing(client, monkeypatch):
    calls = []
    monkeypatch.setattr(documents_router, "create_pending_document", lambda *a: "doc-1")
    monkeypatch.setattr(documents_router, "process_document", lambda *a: calls.append(a))
    r = client.post("/api/documents/upload-document", headers=AUTH, data={"context": "lease"},
                    files={"file": ("lease.txt", b"Rent is 12,000 a month.", "text/plain")})
    assert r.status_code == 202 and r.json()["status"] == "pending" and r.json()["document_id"] == "doc-1"
    # TestClient runs background tasks before returning: the task got the generated values.
    (user_id, doc_id, name, data, ext, mime, desc), = calls
    assert (user_id, doc_id, name, ext, mime, desc) == (USER.id, "doc-1", "lease.txt", ".txt", "text/plain", "lease")


def test_process_document_marks_failed_instead_of_raising(monkeypatch):
    failed = []
    monkeypatch.setattr(document_ingestion, "upload_to_storage", lambda *a: (_ for _ in ()).throw(RuntimeError("storage down")))
    monkeypatch.setattr(document_ingestion, "mark_failed", lambda doc_id, err: failed.append((doc_id, str(err))))
    document_ingestion.process_document(USER.id, "doc-2", "a.txt", b"hi", ".txt", "text/plain", "x")
    assert failed == [("doc-2", "storage down")]


def test_stale_pending_is_shown_as_failed():
    old = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()
    new = datetime.now(timezone.utc).isoformat()
    assert documents_router._present({"id": "a", "status": "pending", "created_at": old})["status"] == "failed"
    assert documents_router._present({"id": "b", "status": "pending", "created_at": new})["status"] == "pending"
