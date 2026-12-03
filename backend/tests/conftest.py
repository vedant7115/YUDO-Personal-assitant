"""
Test setup. Runs before any app module is imported.

Unit tests (default): the env vars below are FORCED to dummy values, so no
unit test can reach the production Supabase project or spend Groq credits,
even on a machine that has a real backend/.env.

Integration tests (YUDO_INTEGRATION=1): values come from backend/.env.test,
which must point at a SEPARATE Supabase test project. We refuse to run if it
points at the same project as backend/.env (production).
"""
import os
import sys

from dotenv import dotenv_values

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

INTEGRATION = os.getenv("YUDO_INTEGRATION") == "1"

if INTEGRATION:
    test_env = dotenv_values(os.path.join(BACKEND, ".env.test"))
    prod_url = (dotenv_values(os.path.join(BACKEND, ".env")).get("SUPABASE_URL") or "").rstrip("/")
    needed = ["SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_ANON_KEY"]
    missing = [k for k in needed if not test_env.get(k)]
    if missing:
        raise RuntimeError(f"backend/.env.test is missing {missing}")
    if test_env["SUPABASE_URL"].rstrip("/") == prod_url:
        raise RuntimeError("backend/.env.test points at PRODUCTION. Use a separate test project.")
    for key in needed:
        os.environ[key] = test_env[key]
    os.environ["GROQ_API_KEY"] = "gsk_test_dummy"  # integration tests never call the LLM
else:
    os.environ["SUPABASE_URL"] = "http://localhost:54321"
    os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "test.dummy.key"
    os.environ["GROQ_API_KEY"] = "gsk_test_dummy"

os.environ["YUDO_TESTING"] = "1"
os.environ["ALLOWED_ORIGINS"] = "http://localhost:5173,http://127.0.0.1:5173"  # CORS tests expect the dev default


def pytest_ignore_collect(collection_path, config):
    """Integration tests only run when YUDO_INTEGRATION=1; unit tests only run without it."""
    is_integration_file = "integration" in collection_path.parts
    if collection_path.is_file() and collection_path.suffix == ".py":
        return is_integration_file != INTEGRATION
    return None
