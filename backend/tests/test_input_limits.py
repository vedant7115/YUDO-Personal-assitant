"""
Input limits, rate limits and error hiding, through the real FastAPI app
(TestClient) with auth and the database stubbed. No network.
"""
import pytest
from fastapi.testclient import TestClient
from types import SimpleNamespace

import main
from middleware.auth import get_current_user
from routers import documents as documents_router
from services import chat_service
from services.rate_limit import limiter
from services.upload_rules import MAX_UPLOAD_BYTES, UploadRejected, check_upload_file, display_name, storage_path_for

USER = SimpleNamespace(id="11111111-1111-1111-1111-111111111111", user_metadata={})
AUTH = {"Authorization": "Bearer " + "x" * 40}


@pytest.fixture
def client(monkeypatch):
    main.app.dependency_overrides[get_current_user] = lambda: USER
    limiter.reset()
    yield TestClient(main.app, raise_server_exceptions=False)
    main.app.dependency_overrides.clear()


# ── upload rules (pure functions) ─────────────────────────────────────────────

@pytest.mark.parametrize("name,data,msg", [
    ("a.pdf", b"", "empty"),
    ("a.exe", b"MZ\x90\x00", "Only PDF"),
    ("a.pdf", b"hello, not a pdf", "not a valid PDF"),
    ("a.txt", b"\x00\x01\x02binary", "not plain UTF-8"),
    ("a.txt", b"\xff\xfe\xfa", "not plain UTF-8"),
    ("big.txt", b"a" * (MAX_UPLOAD_BYTES + 1), "larger than 10 MB"),
], ids=["empty", "exe", "fake-pdf", "binary-txt", "bad-utf8", "too-big"])
def test_upload_rejections(name, data, msg):
    with pytest.raises(UploadRejected, match=msg):
        check_upload_file(name, data)


def test_upload_accepts_real_types():
    assert check_upload_file("Lease.PDF", b"%PDF-1.7 ...") == (".pdf", "application/pdf")
    assert check_upload_file("notes.md", "# Hindi नोट".encode()) == (".md", "text/markdown")


def test_storage_name_is_generated_and_display_name_is_safe():
    path = storage_path_for(USER.id, ".pdf")
    assert path.startswith(USER.id + "/") and path.endswith(".pdf") and ".." not in path
    assert display_name("../../etc/passwd\x00.txt") == "passwd.txt"


# ── through the API ───────────────────────────────────────────────────────────

def test_upload_rejects_wrong_magic_bytes_before_any_storage(client, monkeypatch):
    monkeypatch.setattr(documents_router, "create_pending_document",
                        lambda *a, **k: pytest.fail("nothing may be stored for a rejected file"))
    r = client.post("/api/documents/upload-document", headers=AUTH,
                    files={"file": ("fake.pdf", b"MZ not a pdf", "application/pdf")})
    assert r.status_code == 422 and "not a valid PDF" in r.json()["detail"]


def test_question_length_limit(client):
    r = client.post("/api/agent/chat", headers=AUTH, json={"query": "a" * 2001})
    assert r.status_code == 422


def test_chat_rate_limit_per_user(client, monkeypatch):
    async def fake_answer(user, query):
        return {"answer": "ok", "sources": []}
    monkeypatch.setattr(chat_service, "answer", fake_answer)
    codes = [client.post("/api/agent/chat", headers=AUTH, json={"query": "hi"}).status_code for _ in range(11)]
    assert codes[:10] == [200] * 10 and codes[10] == 429


def test_unexpected_errors_do_not_leak_details(client, monkeypatch):
    async def explode(user, query):
        raise RuntimeError("postgres password=hunter2 at db.internal:5432")
    monkeypatch.setattr(chat_service, "answer", explode)
    r = client.post("/api/agent/chat", headers=AUTH, json={"query": "hi"})
    body = r.json()
    assert r.status_code == 500
    assert "hunter2" not in r.text and body["detail"] == "Something went wrong. Please try again."
    assert body["request_id"] == r.headers["X-Request-ID"]


def test_auth_errors_do_not_leak_details(monkeypatch):
    from middleware import auth as auth_mod

    def boom(token):
        raise RuntimeError("upstream secret detail")
    monkeypatch.setattr(auth_mod.supabase.auth, "get_user", boom)
    r = TestClient(main.app).get("/api/agent/history", headers=AUTH)
    assert r.status_code == 401 and "secret" not in r.text
