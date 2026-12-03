"""/health reports the database state and the version."""
from fastapi.testclient import TestClient

import main
from services import supabase_client


class _Q:
    def __init__(self, fail): self.fail = fail
    def select(self, *a): return self
    def limit(self, *a): return self
    def execute(self):
        if self.fail:
            raise ConnectionError("db down")
        return None


def test_health_ok(monkeypatch):
    monkeypatch.setattr(supabase_client.supabase, "table", lambda name: _Q(False))
    r = TestClient(main.app).get("/health")
    assert r.status_code == 200 and r.json()["database"] == "ok" and r.json()["version"] == main.APP_VERSION
    assert r.headers["X-Request-ID"]


def test_health_reports_db_down_as_503(monkeypatch):
    monkeypatch.setattr(supabase_client.supabase, "table", lambda name: _Q(True))
    r = TestClient(main.app).get("/health")
    assert r.status_code == 503 and r.json()["database"] == "unreachable" and "db down" not in r.text
