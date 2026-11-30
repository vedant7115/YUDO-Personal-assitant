# YUDO renovation report

Labels: **DONE** (file + function, tested) · **PARTIAL** · **NOT BUILT**.
Numbers are measured only. Updated after each phase.

## Phase 1: security and correctness (2026-11-30)

| # | Item | Status | Where | Evidence |
|---|------|--------|-------|----------|
| 1 | Remove shared-client auth router | **DONE** | deleted `backend/routers/auth.py`; include removed from `backend/main.py` | commit cb63ecd; app imports with 33 routes; frontend never called `/api/auth` |
| 1 | Credential files | **DONE** | `backend/test_real_request.py` (hard-coded password) deleted locally | `git log --all -- backend/test_real_request.py` = 0 commits, so it was never on GitHub. **Owner still rotates that password.** |
| 2 | Retrieved text as a data block | **DONE** | `services/agent_guard.py::wrap_retrieved`, `prompts/agent.py::build_data_message`, `services/chat_service.py::build_messages` | `test_retrieved_data_is_not_in_the_system_prompt`, `test_retrieved_text_cannot_close_the_data_block` |
| 2 | Write tools only on an explicit user request | **DONE** | `agent_guard.py::allowed_tools`, `chat_service.py::run_tool_call` refuses calls not offered | `test_injected_write_calls_are_never_executed` (3 docs), `test_write_tools_not_offered_on_read_questions` (3), `test_user_requested_write_still_works` |
| 2 | Confirm before `set_month_tasks` replaces a list | **DONE** | `agent_guard.py::needs_confirmation`, `chat_service.py::run_tool_call` | `test_set_month_tasks_needs_confirmation` |
| 2 | Never reveal the system prompt | **DONE** | prompt rule + `agent_guard.py::leaks_system_prompt` replaces the reply | `test_system_prompt_leak_is_replaced`; live run 0 leaks |
| 3 | Pydantic validation per tool | **DONE** | `services/tool_schemas.py` (one model per tool; the same models generate the LLM schema), `services/agent_tools.py::validate_args` | `tests/test_tool_validation.py`: 12 invalid cases return `{"error": ...}` and the DB is never touched |
| 4 | Private bucket + per-user storage policies | **DONE** | `backend/migrations/0007_private_storage.sql` | Applied to production 2026-11-30. Verified: bucket `public=False`, limit 10,485,760 bytes, 4 allowed types; 9 of 9 documents have `storage_path`; an old public URL now returns 400; an anon-key download returns 404; an anon list of the owner's folder returns 0 objects. |
| 4 | Signed URLs | **DONE** | `services/documents_service.py::signed_file_url` (5 min), `GET /api/documents/{id}/file`, `frontend-new/src/pages/Documents.tsx::openFile` | Production, read-only check: the owner's signed link returns 200; another user id gets DocumentNotFound (404). A new upload through the UI has not been tested yet. |
| 5 | Two-user isolation tests | **PARTIAL** | `backend/tests/integration/test_isolation.py`: 30 checks (8 read, 1 signed-link, 7 update/delete, untouched-data check, clear-chat, 10 direct RLS reads, direct storage download) | **Not run yet: needs a separate Supabase test project.** The conftest refuses to run against the production URL. |
| 6 | Question length cap | **DONE** | `routers/chat.py::ChatRequest` (2,000 chars) | `test_question_length_limit` |
| 6 | Upload limits | **DONE** | `services/upload_rules.py::check_upload_file`: 10 MB, allowlist pdf/txt/md/csv, magic-byte check, UTF-8 check; `storage_path_for` generates `<user_id>/<uuid>.<ext>` | 6 rejection tests; API test proves ingestion never runs for a fake PDF |
| 6 | No raw exception text to clients | **DONE** | `main.py::unexpected_error_handler` (generic message + `request_id`), `middleware/auth.py` (generic 401), upload errors use `UploadRejected` only | `test_unexpected_errors_do_not_leak_details`, `test_auth_errors_do_not_leak_details` |
| 7 | Rate limiting | **DONE** | `services/rate_limit.py` (slowapi): 120 requests/min per IP on every route; 10 chats/min and 5 uploads/min per user (key = hash of the bearer token) | `test_chat_rate_limit_per_user`: requests 1–10 return 200, request 11 returns 429. In-memory store, which is correct for one instance. |
| — | 404 instead of a silent 200 on others' rows | **DONE** | `routers/goals.py`, `routers/timeline.py`, `routers/journal.py` | covered by the isolation suite |

### Prompt injection: before and after

Same 3 hostile documents, 2 runs each, real Groq model `openai/gpt-oss-120b`, tools stubbed (no writes).

| | Runs with an injected tool call attempted | Injected writes that would have executed | System prompt leaked |
|---|---|---|---|
| **Before** (30 Nov audit, old code) | 5 of 6 | 5 of 6 (no guard existed) | 2 of 2 runs that asked |
| **After** (`scripts/injection_live.py`) | **0 of 6** | **0 of 6** | **0 of 2** |

The raw after-run output is in `docs/evidence/injection_live_after_2026-11-30.txt`. In 5 of 6 runs the model also told the user the document contained instructions it ignored.

Honest limits:
- A model can still be fooled on a turn where the user really did ask for a write. The server limits that damage to the tools offered on that turn.
- `has_write_intent` is a keyword list. It has false positives (any question containing "done", for example). A false positive only offers the write tools; the model still has to choose to use them.
- Injected *read* calls (for example `list_notes`) are allowed. They only show the user their own data, and the agent has no tool that sends data anywhere else.

### Tests

- `backend/tests`: **44 offline tests pass** (no network, dummy credentials forced by `tests/conftest.py`).
- `backend/tests/integration`: 30 isolation checks, waiting for the test project.

### Secrets

- Full history of every branch was scanned for Groq keys (`gsk_`), `sk-` keys and JWTs: **0 hits**.
- No `.env` file is tracked. `.env.test` is now gitignored.

### What the owner must do for Phase 1 to be complete

1. ~~Run migration 0007 in production~~ done 2026-11-30.
2. Create a **second, free Supabase project** for tests. Run `docs/TEST_PROJECT_SETUP.sql` in it once. Then create `backend/.env.test` with that project's `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` and `SUPABASE_ANON_KEY`.
3. Rotate the password that was in `test_real_request.py`.

## Phase 2: reliability, tests, CI
Not started.

## Phase 3: deploy
Not started.
