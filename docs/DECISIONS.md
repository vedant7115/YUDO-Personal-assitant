# YUDO — Decision Log

One entry per phase: what changed, why, trade-offs, and a 60-second interview explanation.

---

## Phase 2 — Document linking + real hybrid search (2026-11-13)

### What
1. **Root cause of `embeddings.document_id` = NULL.** Before commit `5312943`,
   `upload_document` wrapped the `documents` insert in `try/except`, logged a
   warning on failure, and only attached `document_id` to chunks `if document_id:`.
   When that insert failed (PostgREST had not picked up the new table yet), chunks
   were stored unlinked and the upload still reported success. In the live DB, all
   6 NULL document chunks predate that commit and none has a `documents` row. The one
   upload after the fix was linked. The 14 `note` rows are NULL by design.
2. **Ingestion moved out of the router** into `services/document_ingestion.py`
   (`create_pending_document → upload_to_storage → extract_text → build_chunk_rows →
   insert_chunks → mark_processed/mark_failed`). The router now only does HTTP.
3. **Link guard.** `insert_chunks` checks that every returned row has the expected
   `document_id`. If not, it raises `DocumentLinkError` and the document is marked
   `failed`. A missing link can no longer be reported as `processed`.
4. **Migration 0003** creates `documents` rows for orphaned chunks, backfills
   `document_id` by `(user_id, file_url)`, and adds
   `CHECK (source_type <> 'document' OR document_id IS NOT NULL)`.
5. **Chat retrieval now uses the `hybrid_match_embeddings` RPC.** Before, it used the
   vector-only `match_embeddings` plus an `ILIKE` on the first keyword, merged in Python
   (RRF). The `fts` column and the RPC from migration 0002 were dead code.
6. The re-rank prompt moved to `prompts/rerank.py`. LLM and embedding functions got
   docstrings with model and cost. `main.py` now configures logging so `services.*`
   INFO lines are visible.

### Verification (real output, 2026-11-13)
- Server started fresh with `--reload` (boot log: `Commit: 3f9cd90`).
- Real `POST /api/documents/upload-document` with the user's JWT:
  - `documents.id = e9f454ef-1786-4915-86bf-b7d0f32dc21e`, `status = processed`, `size_bytes = 169`
  - `embeddings.id = 6252c60c-…`, `document_id = e9f454ef-…` (matches)
  - log: `Document ingested | document_id=e9f454ef-… | chunks=1`
- Real `POST /api/agent/chat` "What is the Zephyr launch code?":
  - log: `POST …/rest/v1/rpc/hybrid_match_embeddings "HTTP/2 200 OK"` and
    `hybrid_match_embeddings called | … | results=8 | top_doc_ids=['e9f454ef-…', None, '06b1b166-…']`
  - answer: `ZEPHYR-7Q-PHASE2`. The top chunk has `similarity 0.567`, `rerank_score 10`, `document_id e9f454ef-…`.
- **Migration 0003 applied** (SQL Editor, 2026-11-13). The first two attempts didn't take
  effect. The likely cause is the editor's "destructive operation" prompt, triggered by
  `DROP CONSTRAINT`. The file now adds the constraint conditionally in a `DO` block.
  - Editor result: `unlinked_document_chunks = 0`, `documents_rows = 8`, `constraint_exists = 1`
  - Checked from the backend: all 8 document chunks resolve to a `documents` row (6 backfilled,
    including the .pptx uploaded twice under two storage URLs, plus `project_orion_spec.txt`
    and `zephyr_phase2_test.txt`).
  - Probe insert of an unlinked document chunk → rejected:
    `violates check constraint "embeddings_document_link_chk"` (code 23514).

### Trade-offs
- **Fusion in SQL (weighted sum) vs. Python RRF.** One round trip, and it uses the GIN
  index and real `websearch_to_tsquery` over all words instead of an `ILIKE` on one
  word. Cost: raw `ts_rank_cd` and cosine scores live on different scales, so the
  0.7/0.3 weights need tuning. RRF is scale-free, so it could move into the SQL later.
- **CHECK constraint plus app guard vs. app guard only.** The DB rule protects against
  any future code path (scripts, other services). The app guard gives a clear error
  and marks the document `failed`. Belt and braces.
- **Backfill by `file_url`.** Every legacy chunk stored its storage URL, so it is a
  reliable key. Legacy `documents` rows get `size_bytes = 0` and a filename parsed
  from the URL, because the original size was never recorded.
- **Re-rank still costs one LLM call per chat** (~$0.0001–0.0002, logged to `agent_logs`).
  Kept because it promoted the right chunk (10 vs. 0) over keyword-similar distractors.

### 60-second interview explanation
"Uploads create a `documents` row, then split the file into chunks and store each
chunk's embedding with a foreign key back to that document. We found every chunk had a
NULL key. The old code swallowed the error when the documents insert failed and kept
going, so uploads looked successful but were orphaned. I made that impossible in two
places: the ingestion service now verifies every inserted chunk carries the right
`document_id` and marks the document failed otherwise, and a CHECK constraint in
Postgres rejects unlinked document chunks outright. A migration backfills the old rows.
I also found our 'hybrid search' wasn't really hybrid: it did vector search plus an
ILIKE on one word. Now chat calls a single Postgres function that runs pgvector cosine
similarity and full-text search together and fuses the scores. An LLM re-ranker then
picks the top five, and its token cost is logged per call. I proved it with a real
upload and a real chat request, showing the DB rows and the RPC log line."

---

## Phase 3 — Honest UI and design system (2026-11-13/14)

### What
- One set of colour tokens (CSS variables, light + dark) mapped into Tailwind; shared
  components in `components/ui/` (Button, Field, Card, Modal, Toast). Every app page rebuilt on them.
- Sidebar on desktop, bottom tab bar on phones. Settings page (name, theme, password, log out).
  Forgot/reset password pages through Supabase Auth.
- Removed everything fake: random note tags, hard-coded "14% storage" and "100% indexed",
  buttons with no behaviour, the "end-to-end encrypted" claim.
- Real features added: edit/delete notes (`notes_service.py`), delete a document with its
  file and chunks (`documents_service.py`).
- Dashboard API runs its queries in parallel threads (`dashboard_service.py`): 3.3 s to about 0.9 s.
- One API client (`lib/api.ts`) with `VITE_API_URL`, so the frontend can be deployed.

### Verification
- Note add, edit, delete and document upload, delete run through the real endpoints with
  the DB row shown at each step; deleting a missing note returns 404.
- Screenshots: landing (desktop + phone), login, and every app page in light mode; phone
  layout of the dashboard with the bottom tab bar.
- **Not verified:** dark mode on app pages; the reset-password email end to end.

### Trade-offs
- Tokens as CSS variables cost one indirection but make dark mode and rebranding a
  one-file change (Phase 4 swapped the whole palette by editing only `index.css`).
- Parallel threads for the dashboard instead of one SQL function: no migration needed,
  easy to read; a single RPC would be faster still.

### 60-second interview explanation
"The first UI was generated and looked it: fifty unused colour tokens, glow on everything,
and several buttons and stats that did nothing. I replaced it with a small design system:
a dozen semantic tokens as CSS variables for light and dark, and five shared components.
Then I rebuilt each page on those and deleted anything without real behaviour behind it,
because a fake button costs more trust than a missing feature. Where users would expect
something, I built it properly: editing a note re-embeds the text so search stays right,
and deleting a document removes the file and, through a cascading foreign key, all its
search chunks."

---

## Phases 4, 5, 7 (first pass) — Brand, chat, Daily Meter (2026-11-14)

### What
- **Brand:** warm paper/ink palette with one iris accent and an `ember` colour reserved
  for streaks; Geist for UI, Geist Mono for numbers, Instrument Serif held for landing headlines.
- **Chat:** the system prompt lives in `prompts/agent.py` (grounding first: answer only from
  the user's data, say "not stored" otherwise, show the entries behind any maths, one nudge
  at most). Tool definitions and execution moved to `services/agent_tools.py`; the turn itself
  to `services/chat_service.py`; the router is 30 lines. History in `chat_messages`
  (migration 0004), last 8 exchanges sent to the model. Answers return slim `sources`.
  Re-rank is skipped when there are 3 or fewer candidates.
- **Daily Meter:** `meter_plans` + `meter_checkins` (migration 0005), `meter_service.py`
  (pure stat functions: streak, average, best weekday, most-skipped task), `/api/meter`
  routes, a page with a hand-drawn SVG line chart and a tasks-by-days grid, and three agent
  tools (`set_month_tasks`, `log_day`, `get_meter_summary`).
- **Today view:** the dashboard now shows today's tasks, what's coming up (events + goal
  deadlines), a one-line capture box and a quiet count row.

### Verification
- Real `POST /api/agent/chat`, signed in: "How much does Ayush owe me?" returned "200 rupees",
  citing the two notes used, both returned as sources. "What is my passport number?" returned
  "I don't have your passport number saved", with no sources.
- Streak/stat functions checked with sample data; type check and production build pass.
- **Before the migrations ran:** the meter API answered 503 "Daily Meter isn't set up yet"
  and the page showed that message; chat worked without history.
- **After migrations 0004 + 0005 (2026-11-15), real requests, signed in:**
  - `PUT /api/meter/tasks` with 3 tasks → `meter_plans` row `month 2026-11-01`,
    `["Gym", "DSA practice", "Read 20 pages"]`; 11 tasks → 400; a task index that
    doesn't exist → 400.
  - Ticks through the API, an un-tick, and a tick + un-tick by clicking the dashboard
    checkbox all changed `meter_checkins` as expected.
  - Chat "I did gym and DSA practice today" → `log_day` added rows
    `(2026-11-15, 0)` and `(2026-11-15, 1)`; stats: streak 3, total 5, best day Saturday,
    most skipped "Read 20 pages".
  - The follow-up "Which of those did I say I did?" was answered from history;
    `chat_messages` held the 4 rows; `DELETE /api/agent/history` emptied it.
- **Two bugs found by this check and fixed:**
  1. The Chat page was blank once history existed. `useEffect(() => el.scrollIntoView())`
     returned the Promise that newer browsers return from `scrollIntoView`, and React
     crashed on clean-up. The effect body now has braces.
  2. The agent's nudge invented a "resume review deadline on 2026-11-20" that is nowhere
     in the user's data. The nudge rule now requires the title and date to appear word for
     word in MEMORY or a tool result. Re-test of three questions: no invented deadline.
- **Still open:** after logging two of three tasks the agent once added "No pending tasks",
  which was wrong (one task was unticked). Dark mode and the reset email remain unchecked.

### Trade-offs
- A tick is a row; no row means not done. Simple to query and to explain; changing the
  task list mid-month only supports renaming and trimming from the end.
- Sources come from the re-rank score (5/10 or more), not from the model saying what it used:
  cheaper and never hallucinated, but it can show a snippet the answer didn't need.
- No streaming yet; the reply arrives in one piece.

### 60-second interview explanation
"The chat prompt's first job is trust: personal questions are answered only from retrieved
memory or tool results, and if it isn't there the agent says so. For money questions it lists
the entries it used. I moved the prompt, the tools and the turn logic out of the router into
their own files so each one fits on a screen. For daily engagement I built Daily Meter: up to
ten tasks a month, one row per tick, and a few pure functions that turn those rows into a
streak and a graph. There is no LLM in that path, so the most-used feature costs nothing to
run, and the agent can still tick tasks through a tool when you tell it what you did."

---

## Phase 8 — Plans, limits and model router (2026-11-17)

### What
- **`services/plans.py`**: Free, Plus (₹149) and Pro (₹399) in one dict: chats per day,
  documents, storage, Daily Meter tasks, and which YUDO model the plan uses.
- **`services/limits.py`**: reads the user's plan from `profiles`, counts usage, and raises
  `LimitReached` when a limit is hit. `main.py` turns that into HTTP 402 with
  `{code, message, plan, limit}`. Checked on chat, document upload and Daily Meter tasks.
- **`services/llm_router.py`**: the only file that calls the LLM. `complete(user_id,
  yudo_model, purpose, messages, ...)` picks the real model from a small table, calls Groq
  and logs the call. `gemini_service.py` is gone; embeddings moved to `services/embeddings.py`.
- **Migration 0006**: `profiles(user_id, plan, plan_until, daily_chat_override)` and a
  `purpose` column on `agent_logs`.
- **UI**: "Plan and usage" card in Settings, an upgrade card in chat on 402, and the Daily
  Meter editor uses the plan's task limit.
- Removed `/notes/query-notes`, `/documents/search-document` and `/memory/query-memory`:
  unused by the app, they called the LLM without logging and with inline prompts.

### Verification (real database, real Groq calls, 2026-11-17)
Run through the real routes with FastAPI's TestClient. Only the JWT check was replaced
by a fixed test user, because the dev ports were held by another project.
- Free with `daily_chat_override = 2`: chat 1 → 200, chat 2 → 200, chat 3 →
  **402** `{"code": "chat_limit", "message": "You've used all 2 chats for today. They
  reset at midnight.", "plan": "free", "limit": 2}`. `/api/plan` showed `chats 2/2`.
- `profiles.plan = 'plus'`: `/api/plan` → Plus, YUDO Core, `chats 2/50`; the next chat → 200.
- Free, 6 Daily Meter tasks → 402 `meter_task_limit`. A 200 MB upload → `storage_limit`
  (service-level check).
- `agent_logs` shows which model served each call:
  `rerank openai/gpt-oss-20b 644 in / 169 out $0.000099` on Free,
  `rerank openai/gpt-oss-120b 488 / 343 $0.000279` on Plus,
  `chat openai/gpt-oss-120b 1368 / 161 $0.000302`. A chat with one tool round logged
  rounds 1 and 2 and counted as one chat.
- The test profile row was deleted afterwards (back to Free, `chats 3/15`).
- **Not verified:** the Settings card and the upgrade card in a browser (they type-check
  and build). YUDO Max and the model picker are not built: they need a provider key and pricing.

### Trade-offs
- **Counting chats from `agent_logs`, not `chat_messages`.** "Clear chat" deletes messages,
  which would have reset the counter. A log row with `purpose = 'chat'` and `iteration = 1`
  is written once per chat and users cannot delete it.
- **No row in `profiles` means Free.** No sign-up trigger to maintain, and a missing table
  degrades to Free instead of breaking chat. Cost: one extra small query per chat.
- **Users can read but not write `profiles`.** Only the service role changes a plan, so
  nobody can upgrade themselves through the public API.
- **Lite and Core answer with the same model today.** `llama-3.1-8b-instant` is no longer
  on Groq, and the small model is not trusted with tool calling and grounding. Lite saves
  money on the re-rank call only (about a third of the Core re-rank cost); the plans differ
  mainly in limits. The `gpt-oss-20b` price in `cost_tracker.py` is an estimate.
- **402 without an Upgrade button.** Payments are not live, and a button that does nothing
  would break the "no fake features" rule.

### 60-second interview explanation
"Every plan limit lives in one dictionary, and one module checks them. When a user chats,
the service first asks: which plan is this user on, and how many chats have they had today?
The count comes from our own cost log, one row per chat, so clearing the chat history
can't reset it. Over the limit, the service raises an exception that a single handler turns
into HTTP 402, and the frontend shows an upgrade card instead of an error. All model calls
go through one router function. Users see our names, YUDO Lite and YUDO Core; the router
maps a name and a purpose, like 'rerank' or 'chat', to a real provider model and logs
tokens, cost and latency. So swapping a model, or adding a premium one, is a one-line
change, and I can show from the log exactly which model served each call and what it cost."

---

## Renovation Phases 1-2: security, reliability, CI (2026-11-30)

**What.** Removed the shared-client auth router. Added a prompt-injection guard
(data block, write tools only on request, server refuses tools that were not
offered, confirmation before replacing the Daily Meter list, prompt-leak
filter). One Pydantic model per tool. Private storage with signed URLs. Upload
allowlist with a magic-byte check. Rate limits. Generic errors with a request
id. A two-user isolation suite. An LLM fallback chain with retry and a
deadline. JSON logs. Plain `def` routes and background uploads. bge-small
embeddings to fit 512 MB. HNSW in a migration. Blank-chunk fix. CI.

**Why.** The audit found five out of six injected tool calls attempted, a
public bucket, a shared-client login bug, no CI, and a backend that would not
fit the free Render instance (542 MB measured).

**Trade-offs.**
- The write-intent check is a keyword list: simple and explainable, but it has
  false positives. A false positive only offers write tools; the model still
  has to choose to use one.
- Rate limits live in process memory, which is fine for one instance; more
  instances would need Redis.
- bge-small is a little weaker than bge-base, but saves 264 MB. The eval
  harness is ready to measure the difference.
- Background tasks die with the process, so a stale-pending rule shows those
  uploads as failed instead of adding a job queue.

**60-second version.** "The audit showed the agent would obey instructions
hidden in an uploaded document. I stopped trusting the model for that: the
server only offers write tools when the user's own message asks for a change,
and it refuses any tool call that was not offered. A fake model that obeys every
injection now executes zero writes in the tests, and the real model attempted
zero out of six. Then I made it production-shaped: private files behind
5-minute signed URLs, rate limits, validated tool arguments, a three-model
fallback chain with a deadline, JSON logs with request ids, and CI that runs 71
tests on every push."
