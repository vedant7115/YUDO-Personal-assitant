"""
Two-user isolation tests against a SEPARATE Supabase test project.

Run:  cd backend && YUDO_INTEGRATION=1 python -m pytest tests/integration -v
Needs backend/.env.test with SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY and
SUPABASE_ANON_KEY of the test project (see docs/TEST_PROJECT_SETUP.sql).

Setup: two throwaway users A and B are created in the test project with
random emails and passwords (never printed) and deleted afterwards. B's data
is created through the real API with B's real token. Then, with A's real
token, we try to read, update and delete each of B's rows and files, and
check with the admin client that B's data is untouched.

No mocks for auth or the database: the real JWT check, the real routers and
the real Postgres/Storage are used. Only the embedding model is stubbed (to
keep the test fast); the LLM is never called.
"""
import os
import secrets
import uuid

import pytest
from fastapi.testclient import TestClient
from supabase import ClientOptions, create_client

import main
from services import notes_service
from routers import notes as notes_router

URL = os.environ["SUPABASE_URL"]
admin = create_client(URL, os.environ["SUPABASE_SERVICE_ROLE_KEY"])
FAKE_VECTOR = [0.01] * 768


def _new_user():
    """Create a confirmed throwaway user; return (id, access_token)."""
    email = f"yudo-isolation-{uuid.uuid4().hex[:10]}@example.com"
    password = secrets.token_urlsafe(24)
    user = admin.auth.admin.create_user({"email": email, "password": password, "email_confirm": True}).user
    anon = create_client(URL, os.environ["SUPABASE_ANON_KEY"])
    session = anon.auth.sign_in_with_password({"email": email, "password": password}).session
    return user.id, session.access_token


@pytest.fixture(scope="module")
def world():
    """Users A and B, plus one of each kind of row owned by B (made via the API as B)."""
    notes_service.generate_embedding = lambda text: FAKE_VECTOR
    notes_router.generate_embedding = lambda text: FAKE_VECTOR
    client = TestClient(main.app)
    a_id, a_token = _new_user()
    b_id, b_token = _new_user()
    A = {"Authorization": f"Bearer {a_token}"}
    B = {"Authorization": f"Bearer {b_token}"}

    assert client.post("/api/notes/add-note", headers=B, json={"note": "B-SECRET-NOTE"}).status_code in (200, 201)
    assert client.post("/api/timeline", headers=B, json={"event_title": "B-SECRET-EVENT", "event_date": "2026-12-01"}).status_code in (200, 201)
    assert client.post("/api/goals", headers=B, json={"goal_title": "B-SECRET-GOAL"}).status_code in (200, 201)
    assert client.post("/api/journal", headers=B, json={"entry_text": "B-SECRET-JOURNAL"}).status_code in (200, 201)
    assert client.put("/api/meter/tasks", headers=B, json={"tasks": ["B-SECRET-TASK"]}).status_code in (200, 201)
    admin.table("chat_messages").insert({"user_id": b_id, "role": "user", "content": "B-SECRET-CHAT"}).execute()

    # B's document: a real file in the private bucket + its documents row.
    path = f"{b_id}/{uuid.uuid4().hex}.txt"
    admin.storage.from_("documents").upload(path=path, file=b"B-SECRET-FILE", file_options={"content-type": "text/plain"})
    doc = admin.table("documents").insert({"user_id": b_id, "filename": "b.txt", "storage_path": path,
                                           "status": "processed", "size_bytes": 13}).execute().data[0]

    ids = {
        "note": admin.table("embeddings").select("id").eq("user_id", b_id).eq("source_type", "note").execute().data[0]["id"],
        "event": admin.table("timeline").select("id").eq("user_id", b_id).execute().data[0]["id"],
        "goal": admin.table("goals").select("id").eq("user_id", b_id).execute().data[0]["id"],
        "journal": admin.table("journal").select("id").eq("user_id", b_id).execute().data[0]["id"],
        "document": doc["id"],
    }
    yield {"client": client, "A": A, "B": B, "a_id": a_id, "b_id": b_id, "a_token": a_token,
           "ids": ids, "path": path}

    admin.storage.from_("documents").remove([path])
    for uid in (a_id, b_id):
        admin.auth.admin.delete_user(uid)  # rows cascade via ON DELETE CASCADE


# ── A cannot READ B's data through the API ───────────────────────────────────

@pytest.mark.parametrize("path", [
    "/api/notes/list-notes", "/api/timeline", "/api/goals", "/api/journal", "/api/meter",
    "/api/agent/history", "/api/documents/list-documents", "/api/dashboard/stats",
])
def test_a_cannot_read_b(world, path):
    r = world["client"].get(path, headers=world["A"])
    assert r.status_code == 200
    assert "B-SECRET" not in r.text and world["ids"]["document"] not in r.text


def test_a_cannot_get_a_signed_link_to_b_file(world):
    r = world["client"].get(f"/api/documents/{world['ids']['document']}/file", headers=world["A"])
    assert r.status_code == 404


def test_b_can_get_own_signed_link(world):
    """Positive control: the owner can open the file."""
    r = world["client"].get(f"/api/documents/{world['ids']['document']}/file", headers=world["B"])
    assert r.status_code == 200 and "token=" in r.json()["url"]


# ── A cannot UPDATE or DELETE B's data through the API ───────────────────────

@pytest.mark.parametrize("method,path_tpl,body", [
    ("put", "/api/notes/{note}", {"note": "hacked by A"}),
    ("delete", "/api/notes/{note}", None),
    ("delete", "/api/timeline/{event}", None),
    ("put", "/api/goals/{goal}", {"status": "completed"}),
    ("delete", "/api/goals/{goal}", None),
    ("delete", "/api/journal/{journal}", None),
    ("delete", "/api/documents/{document}", None),
])
def test_a_cannot_change_b(world, method, path_tpl, body):
    path = path_tpl.format(**world["ids"])
    r = getattr(world["client"], method)(path, headers=world["A"], **({"json": body} if body else {}))
    assert r.status_code == 404


def test_b_data_untouched_after_attacks(world):
    b = world["b_id"]
    assert admin.table("embeddings").select("content").eq("id", world["ids"]["note"]).execute().data[0]["content"] == "B-SECRET-NOTE"
    assert admin.table("timeline").select("id").eq("id", world["ids"]["event"]).execute().data
    assert admin.table("goals").select("status").eq("id", world["ids"]["goal"]).execute().data[0]["status"] == "pending"
    assert admin.table("journal").select("id").eq("id", world["ids"]["journal"]).execute().data
    assert admin.table("documents").select("id").eq("id", world["ids"]["document"]).execute().data
    assert admin.table("meter_plans").select("tasks").eq("user_id", b).execute().data[0]["tasks"] == ["B-SECRET-TASK"]
    assert admin.table("chat_messages").select("id").eq("user_id", b).execute().data


def test_a_clearing_chat_does_not_clear_b(world):
    assert world["client"].delete("/api/agent/history", headers=world["A"]).status_code in (200, 201)
    assert admin.table("chat_messages").select("id").eq("user_id", world["b_id"]).execute().data


# ── A cannot reach B's rows or files DIRECTLY with the public anon key ───────

def _client_as(token: str | None):
    """A plain supabase-js-style client with the public anon key, optionally signed in as a user."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return create_client(URL, os.environ["SUPABASE_ANON_KEY"], options=ClientOptions(headers=headers))


@pytest.mark.parametrize("table", ["documents", "embeddings", "timeline", "goals", "journal",
                                   "chat_messages", "meter_plans", "meter_checkins", "profiles", "agent_logs"])
def test_rls_blocks_direct_reads_of_b(world, table):
    rows = _client_as(world["a_token"]).table(table).select("*").eq("user_id", world["b_id"]).execute().data
    assert rows == []


def test_storage_policy_blocks_direct_download_of_b_file(world):
    for token in (world["a_token"], None):  # signed in as A, and not signed in at all
        with pytest.raises(Exception):
            _client_as(token).storage.from_("documents").download(world["path"])
