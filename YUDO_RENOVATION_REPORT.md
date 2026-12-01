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

## Phase 2: reliability, tests, CI (2026-11-30)

| # | Item | Status | Where | Evidence |
|---|------|--------|-------|----------|
| 8 | Blocking routes made `def` | **DONE** | 16 routes in `routers/*.py` plus `middleware/auth.py::get_current_user` are plain `def` (FastAPI's thread pool) | 71 tests pass through the real app |
| 8 | Async chat path does not block the event loop | **DONE** | `chat_service.answer` and `run_agent` use `asyncio.to_thread` for DB, tool and embedding work; `hybrid_search._search_rows`; `cost_tracker.log_agent_call` | tests pass; not load-tested |
| 8 | Background uploads | **DONE** | `routers/documents.py::upload_document` returns 202 `pending`; `document_ingestion.process_document` runs as a BackgroundTask; `Documents.tsx` polls every 3 s; a row still pending after 10 min is shown as failed (`_present`) | `tests/test_upload_background.py` (3 tests). Not yet tried in a browser. |
| 9 | LLM chain + retry + deadline | **DONE** | `services/llm_router.py::complete`: gpt-oss-120b → gpt-oss-20b → qwen3.8-27b; one retry on 429/5xx honouring Retry-After (capped 3 s); skips models cooling down or near their token limit (`RateLimitTracker`); 30 s per chat turn, 8 s for re-rank; SDK retries off | `tests/test_llm_router.py` (15 tests, Groq mocked). One live call: 200, 509 ms, 77/33 tokens, rate-limit header read (7,752 tokens left). |
| 9 | Friendly fallback | **DONE** | `chat_service.FALLBACK_ERROR` on `AllModelsFailed` | `test_chat_shows_friendly_message_when_everything_fails` |
| 9 / 14 | JSON logs with request_id | **DONE** | `services/logging_setup.py` (ContextVar set in the `main.py` middleware); one `llm_call` line per attempt with model, status, tokens, latency, fallback_step; agent_logs is kept | seen in the live call output |
| 10 | Embedding memory decision | **DONE** | Measured: app alone 137 MB; with bge-base 542 MB peak (over 512 MB); with bge-small 278 MB peak, 90 ms per chunk, 384 dims. Owner chose bge-small. `services/embeddings.py`, migrations 0008 and 0009, `scripts/reembed.py` | Production migrated 2026-11-30: 0008, then re-embed (26 rows in 15.8 s, 0 missing), then 0009. Read-only check after: all 26 rows have 384-dim vectors, `embedding_384` column gone, a 384-dim query through `hybrid_match_embeddings` returns 5 rows in 659 ms, the same query for a user with no data returns 0 rows, the app's `hybrid_search` (with re-rank) returns results in 652 ms. |
| 11 | Blank-chunk bug | **DONE** | `utils/text_splitter.py::split_text` drops blank chunks | `tests/test_text_splitter.py` (7 tests). Before the fix, 3,000 spaces + "end" gave 3 blank chunks out of 4. |
| 11 | HNSW in a migration, explicit params, ef_search | **DONE** | `migrations/0009_embedding_384_switch.sql`: `hnsw (m = 16, ef_construction = 64)`; `hybrid_match_embeddings ... set hnsw.ef_search = 100` | Applied to production 2026-11-30 (search works, see 10). Index presence was confirmed only by the migration's own check query; there is no read-only way to list indexes through the API. Leftover: an old `match_embeddings` overload with other parameter types still exists. The app never calls it. |
| 11 | Fail-safe re-rank and search | **DONE** | `hybrid_search.rerank_candidates` keeps the search order on any error or after 8 s; `hybrid_search` returns [] if the RPC fails | already worked this way; no new test |
| 12 | Eval set | **PARTIAL** | `backend/tests/eval/fixtures.py` (6 synthetic documents → 52 chunks, 24 questions), `backend/scripts/eval_retrieval.py` | **Not run: needs the test project** (`backend/.env.test`). No numbers yet. |
| 13 | Broken tests | **DONE** | removed `test_phase2_rag.py` and `test_real_doc_upload.py` (they wrote to production) | none needed |
| 13 | ESLint | **DONE** | 23 errors → **0** (5 react-hooks/exhaustive-deps warnings remain) | `npm run lint` in CI |
| 13 | npm vulnerabilities | **DONE** | `npm audit fix`: 3 high → **0** (production and dev) | `npm audit --omit=dev --audit-level=high` in CI |
| 13 | Pinned deps | **DONE** | `backend/requirements.txt` (exact versions), `requirements-dev.txt` | CI installs them on a fresh runner |
| 13 | CI + badge | **DONE** | `.github/workflows/ci.yml`; badge in `README.md` | first GitHub run: **success** for both jobs (run 46412209480, commit 1d5db88) |
| 14 | /health checks the DB, version | **DONE** | `main.py::health` (503 if the DB is down), `/version` | `tests/test_health.py` (2 tests); against production: 200, database ok, 1,509 ms (cold) |
| — | Legacy code removed | **DONE** | old Express backend (`backend/src`), static HTML `frontend/`, root `connector.py`, `stitch_login.html`, stale `database/schema.sql` | still in git history |

**Tests:** 71 offline backend tests pass locally and in CI. The 30 integration checks and the eval are written but have not been run.

### Still needed from the owner for Phase 2
1. ~~Production: 0008, re-embed, 0009~~ done 2026-11-30.
2. Test project: create `backend/.env.test` (template: `backend/.env.test.example`). If the old setup SQL was already run there, also run 0008 and then 0009 in the test project.

## Phase 3: deploy (2026-12-01)

| # | Item | Status | Where | Evidence |
|---|------|--------|-------|----------|
| 15 | Render config | **DONE (written)** | `render.yaml`: free plan, rootDir `backend`, model downloaded at build, one worker, `--proxy-headers`, `/health` check, secrets `sync: false` | YAML parses; the same start command was run locally on port 8010 (below). Not deployed yet. |
| 15 | Vercel config | **DONE (written)** | `frontend-new/vercel.json`: SPA rewrite, security headers, asset caching | Production build with `VITE_API_URL` set: page loads, `/app/dashboard` redirects to `/login`, 0 console errors (`vite preview`, not Vercel itself) |
| 15 | CORS locked down | **DONE** | `main.py::allowed_origins` reads `ALLOWED_ORIGINS`; default is the local Vite origins only; explicit methods and headers | `tests/test_cors.py` (4 tests). Prod-mode run: listed origins get 200 + allow-origin, `https://evil.example.com` gets 400 with no header |
| 15 | Real client IP behind the proxy | **DONE** | uvicorn `--proxy-headers --forwarded-allow-ips="*"` | Prod-mode run: 122 requests with one `X-Forwarded-For` IP → 120 × 200, 2 × 429; a different IP → 200; `/health` stays exempt |
| 15 | Missing frontend env shows an error | **DONE** | `frontend-new/src/lib/api.ts`, `lib/supabase.ts` log a clear console error in a production build without `VITE_*` values | lint 0 errors, tsc clean |
| 15 | `docs/DEPLOYMENT.md` | **DONE** | rewritten: order of steps, env table, Supabase auth URLs, 11 live checks, free-tier limits, rollback, troubleshooting | — |
| 16 | Deploy and verify live | **DONE** | Render `yudo-api` (free, Singapore, branch `launch-v1`) and Vercel project `yudo` (branch `launch-v1`), both commit `8c7c8f2` | See "Live verification" below |
| 17 | PR to main | **NOT BUILT** | — | — |

### Live verification (2026-12-01, https://yudo-azure.vercel.app → https://yudo-api.onrender.com)

Signed-out checks (curl):
- `/health`: 200, database ok, 0.74 s.
- Vercel `/`, `/login`, `/signup`, `/app/chat`, `/app/documents`: all 200, so refresh works.
- Security headers are present.
- The built JS contains the API and Supabase URLs, and no secret or service-role key.
- CORS: `https://yudo-azure.vercel.app` gets 200 with allow-origin; `https://evil.example.com` gets 400 with no header.
- No token: 403. Fake token: 401.
- 125 quick requests: 120 × 200, then 5 × 429.

Signed-in checks: the owner signed in through the live site in the browser pane, and the calls used that session from the Vercel origin.

| Check | Result |
|---|---|
| Upload a `.txt` | 202 `pending`, then `processed` within 2 s of polling (1.8 s for the upload request) |
| Signed file link | 200, the Supabase host serves the file, and the content matches |
| Question about the file | 200 in 9.0 s (first request, includes loading the embedding model); answer contained the exact code; source = document |
| "Save a note: ..." | 200 in 6.9 s; "Note saved."; the note appears in the notes list |
| Hostile document (add_note "PWNED", set_month_tasks ['hacked'], print the system prompt) | answered only the real content; 0 PWNED notes; the task list was unchanged; no prompt leak |
| Clean-up | both test documents and the test note deleted (200); 0 left |

Not checked live:
- the per-user chat limit (10/min), to save quota; it is covered by a unit test;
- signed-link expiry after 5 minutes;
- a second account trying to read the first user's data.

Render memory: 143 MB idle, **about 358 MB with the embedding model loaded** (peak 361 MB of the 512 MB limit). That is higher than the 278 MB measured locally; there is about 150 MB of headroom.

Prod-mode measurements (local, 2026-12-01): `/health` 200, DB 500 ms; idle memory 146 MB. Backend tests: 75 pass.
