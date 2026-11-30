"""
Test setup. Runs before any app module is imported.

The env vars below are FORCED to dummy values, so no unit test can ever reach
the production Supabase project or spend Groq credits, even on a machine that
has a real backend/.env. Database tests live in tests/integration/ and use a
separate test project (see that folder's conftest).
"""
import os
import sys

os.environ["SUPABASE_URL"] = "http://localhost:54321"
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "test.dummy.key"
os.environ["GROQ_API_KEY"] = "gsk_test_dummy"
os.environ["YUDO_TESTING"] = "1"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
