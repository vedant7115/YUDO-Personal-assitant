"""CORS: only the configured frontends may call the API from a browser."""
from fastapi.testclient import TestClient

import main

PREFLIGHT = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization,content-type"}


def preflight(origin: str):
    return TestClient(main.app).options("/api/agent/chat", headers={"Origin": origin, **PREFLIGHT})


def test_local_dev_origin_is_allowed_by_default():
    r = preflight("http://localhost:5173")
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_unknown_origin_is_refused():
    r = preflight("https://evil.example.com")
    assert r.status_code == 400
    assert "access-control-allow-origin" not in r.headers


def test_allowed_origins_reads_the_env_list(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", " https://yudo.vercel.app/ , https://www.yudo.app,, ")
    assert main.allowed_origins() == ["https://yudo.vercel.app", "https://www.yudo.app"]


def test_allowed_origins_defaults_to_local_dev(monkeypatch):
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    assert main.allowed_origins() == ["http://localhost:5173", "http://127.0.0.1:5173"]
