# YUDO — Master Plan (single source of truth)

**Read this first, every session.** It says what YUDO is, what is already built,
what to build next and in what order, and how to check each piece. Any model
(Fable, Opus, anyone) should be able to continue from here without the chat history.

Rules for how code is written live in `/CLAUDE.md`. Decisions already made are
logged in `docs/DECISIONS.md`. This file is the plan; update the **Status board**
whenever a task is finished.

---

## 1. What YUDO is (the game)

YUDO is a **personal memory operating system**. A user saves their life into it
(documents, IDs, notes, deadlines, goals, journal, daily habits) and gets it back
by asking in plain language. Answers come from the user's own data, with sources,
and YUDO says "I don't have that" instead of guessing.

The long-term move: **YUDO becomes the memory layer for every AI the user already
uses.** A user connects YUDO to Claude, Cursor or any other assistant through an
MCP key. From then on, that assistant can read and write the user's YUDO memory.
The user's memory lives in one place and follows them everywhere. The website and
app are how memory gets *in*; MCP is how it becomes useful *everywhere*.

Three things have to be true for that to work:
1. **Trust.** Exact facts (an Aadhaar number, a date, an amount) are never invented.
2. **Habit.** The user has a reason to open YUDO every day, so memory keeps growing.
3. **Cheap to run.** A free user costs a few rupees a month, so the free tier can be generous.

Launch audience: students and early-career job-seekers in India (placement tests,
interviews, certificates, deadlines, small money ledgers between friends).

---

## 2. Status board

Branch: `launch-v1` (not pushed, not merged to `main`). Update this table as work lands.

| Phase | What | Status |
|---|---|---|
| 1–2 | RAG core: upload → chunks linked by `document_id`, hybrid search RPC, re-rank, agent tools, cost logging | ✅ done, verified (`DECISIONS.md` Phase 2) |
| 3 | Honest UI: design tokens, shared components, responsive layout, fake UI removed, notes edit/delete, document delete, password reset, settings | ✅ built; dark mode and reset email still unchecked |
| 4 | Brand and design pass (palette, fonts, landing, dashboard) | 🟡 palette, fonts, Today dashboard done; landing rebuild + pricing section left |
| 5 | Chat that feels like a product: prompts in `prompts/`, history, sources, grounding rules | 🟡 grounding, history and Clear chat verified (2026-11-15); streaming left |
| 6 | Vault guardrails: private files, exact ID lookup, masked reveal | ⬜ |
| 7 | Daily Meter + retention loop (today view, streaks, reminders) | 🟡 meter + Today view verified end to end (2026-11-15); reminders and weekly review left |
| 8 | Plans, limits and model router (Free / Plus / Pro) | 🟡 built (2026-11-17), checked at the service layer; needs migration 0006, then the HTTP 402 + upgrade card check. YUDO Max and the model picker wait for a provider key and pricing |
| 9 | YUDO MCP server + personal keys | ⬜ |
| 10 | Payments (Razorpay) | ⏸ deferred by owner (2026-11-14): after launch |
| 11 | Deploy + launch checklist | ⬜ |

**Migrations 0004 + 0005 are applied** (owner ran `docs/RUN_THIS_SQL.sql`, 2026-11-15).

**Waiting on the owner:** paste `docs/RUN_THIS_SQL.sql` (now migration 0006) into the
Supabase SQL Editor. Until then chat works but LLM calls are **not logged** to `agent_logs`
and limits are not enforced.

**Phase 3 leftovers:**
- [ ] Look at every signed-in page in dark mode; fix what breaks. (Phone width checked on the dashboard.)
- [ ] Test the password reset email end to end (needs the owner's inbox).
- [x] Write the Phase 3 entry in `docs/DECISIONS.md`.
- [ ] Decide what to do with the six untracked `backend/test_*.py` scripts (move real ones to `backend/tests/`, delete the rest; `test_real_request.py` has a hard-coded test password).

**Owner instruction (2026-11-14):** build everything that needs little owner input
first; park the rest. Order now: 3 leftovers → 4 → 5 → 7 → 8 → 9, then 6 (needs the
bucket flip and `VAULT_KEY`), 11 (needs accounts and a domain), 10 (Razorpay, last).
Migrations are written as we go and handed to the owner as one paste.

**Original launch scope:** Phases 3 leftovers → 4 → 5 → 6 → 7 → 8 (limits only) → 11.
MCP (9) is the headline feature right after launch; payments (10) switch on when
Razorpay KYC clears. Until then Plus/Pro are granted by hand (a `plan` column).

---

## 3. Where things are

```
backend/
  main.py                    FastAPI app, routers, logging
  middleware/auth.py         get_current_user: checks the Supabase JWT
  routers/                   HTTP only (auth, chat, documents, notes, memory,
                             timeline, goals, journal, dashboard, usage)
  services/                  business logic
    document_ingestion.py    upload pipeline + document_id link check
    documents_service.py     count / delete documents
    notes_service.py         edit / delete notes
    dashboard_service.py     dashboard numbers, parallel queries
    hybrid_search.py         hybrid_match_embeddings RPC + LLM re-rank
    embeddings.py            FastEmbed embeddings (local, $0)
    llm_router.py            the one place that calls the LLM; YUDO Lite/Core -> real models
    plans.py                 the three plans and their limits (single source of truth)
    limits.py                usage counts and limit checks (raise LimitReached -> HTTP 402)
    cost_tracker.py          price table + agent_logs insert
  prompts/rerank.py          the only prompt moved out so far
  migrations/0001..0003      numbered SQL, run by hand in Supabase SQL Editor
frontend-new/src/
  lib/api.ts                 the one API client (VITE_API_URL)
  lib/theme.ts, format.ts    theme + date helpers
  components/ui/             Button, Field, Card, Modal, Toast
  components/Layout.tsx      sidebar (desktop) + bottom tabs (phone)
  components/AuthShell.tsx   shared frame for login/signup/reset
  pages/                     Landing, Login, Signup, ForgotPassword, ResetPassword,
                             Dashboard, Chat, Documents, Notes, Timeline, Goals,
                             Journal, Settings
.claude/launch.json          dev servers: "backend" (8000), "frontend" (5173)
```

Dead code to delete in Phase 11: `backend/src/` (old Express backend),
`frontend/` (old HTML), root `connector.py`, `stitch_login.html`.

Known debts (fix inside the phase that touches them):
- `chat.py` still builds its system prompt inline and reaches Supabase directly from the router.
- `generate_response` and `process_notes` do not log to `agent_logs`.
- `memory.py` router has no UI; `/auth/*` backend routes are unused (the frontend talks to Supabase Auth directly).
- CORS is `*`.

---

## 4. Working rules (short version; full rules in CLAUDE.md)

- Plan → owner approves → implement. One phase at a time.
- Routers do HTTP only. Logic in `services/`. Prompts in `prompts/`. One DB layer.
- Small functions, plain names, a comment wherever the *why* is not obvious. The owner
  must be able to explain every file in an interview.
- Every function that calls an LLM or embedding model: docstring with purpose,
  inputs, outputs, model, rough cost.
- No button, number or success message without real behaviour behind it.
- Every query filtered by the signed-in user. RLS on every new table.
- Every LLM call logged to `agent_logs`.
- "Done" means shown: real request, real DB rows, real screenshot. Never "should work".
- Migrations: next number in `backend/migrations/`, idempotent, ends with
  `NOTIFY pgrst, 'reload schema';`. **The owner runs them** in the Supabase SQL Editor
  (no direct SQL access from the agent). Avoid `DROP` statements: the editor shows a
  "destructive operation" prompt and a cancelled prompt runs nothing.
- After each phase: entry in `docs/DECISIONS.md` (what, why, trade-offs, 60-second
  interview explanation), tick the status board here, commit.

**Environment traps already hit:**
- Uvicorn `--reload` is unreliable on this OneDrive folder. After backend changes,
  **stop and start** the backend, then confirm the new route appears in `/openapi.json`.
- Vite caches Tailwind config. After editing `tailwind.config.js`, restart the frontend.
- Supabase free tier pauses after inactivity (HTTP 521). The owner restores it in the dashboard.
- The first upload after a backend start is slow (~60 s): FastEmbed loads its model.
- Browser-pane clicks misfire while a viewport size is emulated. Clear emulation before clicking.

---

## 5. Product: features by pillar

| Pillar | Have today | Add |
|---|---|---|
| **Capture** | Upload PDF/text, notes, timeline, goals, journal, chat tools that save all of these | Quick-capture box on every page; image OCR for ID photos (later); Telegram bot (later) |
| **Recall** | Hybrid search + re-rank, chat answers | Sources under every answer, chat history, exact vault lookup, "open the file" links |
| **Vault** | Files stored (public URLs: must change) | Private bucket + signed links, extracted ID fields, masked values with Reveal |
| **Habit** | Nothing | Daily Meter, Today view, streaks, reminders, weekly review |
| **Everywhere** | Nothing | MCP server + personal keys |

### Daily Meter (the owner's idea, Phase 7)
The user picks up to 10 daily tasks for a month. Each day they tick what they did.
- Line graph: one point per day, y = tasks done (0–10), across the month.
- Grid: tasks × days, filled or empty.
- Stats: current streak, monthly average, best weekday, most-skipped task.
- Chat tools: `set_month_tasks`, `log_day`, `get_meter_summary` ("did gym and DSA today").
- Ticking is a plain DB write: no LLM call, no cost.

### Retention loop (why someone comes back tomorrow)
1. **Today view** on the dashboard: today's Daily Meter ticks, deadlines in the next
   7 days, one "on this day" memory, one-line journal prompt. Useful in 10 seconds.
2. **Streaks** on Daily Meter and journal. A streak freeze once a week on paid plans.
3. **Reminders**: email (and later Telegram/push) 2 days and 1 day before a timeline
   date or goal deadline, plus document expiry dates found during upload.
4. **Weekly review** every Sunday: what you did, what slipped, what's due next week.
   Built from the user's own rows; one cheap LLM call per user per week.
5. **Chat nudges**: after answering, YUDO may add at most one useful follow-up drawn
   from the user's data (a deadline in 2 days, an unticked task). Never more than one,
   never generic, never when the user is mid-task.
6. **Memory grows in value**: the more that is saved, the better MCP and chat get.
   Show a simple count ("214 things remembered") so the user sees it grow.

Reason to join on day one: the money ledger ("who owes me?") and the ID lookup
("what's my PAN?") both pay off within the first five minutes.

---

## 6. Business model

Three plans. Prices in INR, billed monthly through Razorpay (UPI works).

| | **Free** | **Plus ₹149/mo** | **Pro ₹399/mo** |
|---|---|---|---|
| Chats per day | 15 | 50 | 150 |
| Model | YUDO Lite | YUDO Core | YUDO Core + YUDO Max (300 msgs/mo) |
| Documents | 25 files / 100 MB | 500 files / 2 GB | 5,000 files / 10 GB |
| Notes, timeline, goals, journal | unlimited | unlimited | unlimited |
| Daily Meter | 5 tasks | 10 tasks + streak freeze | 10 tasks + streak freeze |
| Vault ID lookup | ✓ | ✓ | ✓ |
| Reminders | email | email + Telegram | email + Telegram |
| Weekly review | — | ✓ | ✓ |
| **MCP key** (use YUDO inside Claude and others) | — | read only | read + write, 3 keys |
| Resume builder (later) | — | — | ✓ |
| Bring your own API key (later) | — | — | ✓ |

**Model names are ours, not the provider's.** "YUDO Lite / Core / Max" map to
real models in one registry (Phase 8). Swapping the model behind a name needs no UI
change, and one day a name can point at YUDO's own tuned model.

| YUDO name | Today | Used for |
|---|---|---|
| Lite | `openai/gpt-oss-20b` on Groq for re-rank; `openai/gpt-oss-120b` for the chat answer (tool calling). `llama-3.1-8b-instant` is no longer offered by Groq | Free |
| Core | `openai/gpt-oss-120b` on Groq | Plus, Pro |
| Max | a top model (Claude Sonnet 5.5 / Opus 5.5 class) | Pro, capped |

**Unit cost (estimates, from the price table in `cost_tracker.py`; re-check Groq's
current prices before launch):** one chat ≈ 3,000 input + 350 output tokens across
re-rank and agent calls ≈ $0.0007 ≈ ₹0.06 on Core.
- Free at the full 15/day all month ≈ ₹27; a typical free user (3–5/day) ≈ ₹5–9. Phase 8 cuts this further (skip re-rank on clear hits, Lite for simple turns).
- Plus at the full 50/day ≈ ₹90 against ₹149. Typical ≈ ₹20.
- Pro: Core usage ≈ up to ₹270 at the absolute cap, typical ≈ ₹40. **The Max allowance
  must be priced from the provider's current rate before it is switched on**; set the
  monthly cap so worst-case Max spend stays under ~40% of ₹399.
- **MCP is nearly free for us**: a memory search is a local embedding + one SQL call,
  and the user's own assistant pays for the tokens. That is why MCP can sit in Plus.
- Fixed costs to plan for: Supabase Pro (so the DB never pauses), Render, domain, email.

Free → paid triggers (shown at the moment of need, never as nagging): hitting the
daily chat cap, the 26th document, wanting the MCP key, wanting the weekly review.

---

## 7. Design direction (Phase 4)

Why it still reads as "AI-made": one purple, default Inter everywhere, cards of equal
weight, sci-fi leftovers on the landing page, stock-looking images. The fix is
restraint plus a few deliberate choices.

**Palette** (replace the values in `src/index.css`; names stay the same):

| Token | Light | Dark | Use |
|---|---|---|---|
| `bg` | `#FAFAF7` warm paper | `#0C0C0F` | page |
| `surface` | `#FFFFFF` | `#141418` | cards |
| `surface-2` | `#F1F0EB` | `#1C1C22` | hover, wells |
| `line` | `#E4E2DA` | `#26262E` | borders |
| `ink` | `#16161A` | `#EDEDF0` | text |
| `muted` | `#6B6A72` | `#9A99A5` | secondary text |
| `accent` | `#5B3DF5` iris | `#8B7BFF` | primary actions, links |
| `ember` (new) | `#E8590C` | `#FF8A4C` | streaks, Daily Meter highs: the only warm colour |
| `success` / `warning` / `danger` | `#15803D` / `#B45309` / `#B91C1C` | `#4ADE80` / `#FBBF24` / `#F87171` | status only |

Check every text/background pair for 4.5:1 contrast before shipping.

**Type** (Google Fonts, free):
- **Instrument Serif**: landing headlines and big numbers only. This is the one
  memorable choice; it makes the brand feel written, not generated.
- **Geist**: all UI text.
- **Geist Mono**: IDs, amounts, dates in tables, the masked vault values.
- Scale: 12 / 14 / 16 / 20 / 28 / 40 / 64. Nothing in between.

**Imagery and backgrounds:**
- Keep the 3D head as the single brand image (landing hero, auth pages). Remove the
  robot pillars image; replace that section with real product screenshots in a
  browser frame (dark and light), captured from the running app.
- App pages: flat `bg`, no gradients, no glow, no floating particles. Depth comes
  from one border and one soft shadow.
- Landing: a faint paper-grain texture and one slow iris glow behind the hero. Nothing else moves.

**Layout and feel:**
- Dashboard becomes the **Today view** (section 5): meter ticks, upcoming deadlines,
  on-this-day, quick capture. Counts move to a single quiet row.
- Motion only where it carries meaning: a tick filling in, the meter line drawing,
  a streak number counting up, a toast. 150–200 ms, no bounce.
- Keyboard: `Ctrl+K` opens quick capture / search from anywhere.
- Landing page order: hero → 3 real screenshots → "ask, don't search" demo strip →
  Daily Meter → "works inside Claude" (MCP) → pricing → privacy → FAQ → footer.
- Copy voice: plain, second person, concrete examples from student life. No "neural",
  "core", "nebula", "initialize".

---

## 8. Chat behaviour (Phase 5)

Move every prompt to `backend/prompts/` (`agent.py`, `rerank.py`, `weekly_review.py`).
The agent prompt must state, in this order:

1. **Who it is**: YUDO, the user's personal memory. Warm, brief, direct. Today's date
   and the user's first name are passed in.
2. **Grounding**: answer personal questions only from the provided context or tool
   results. If it isn't there, say so and offer to save it. Never invent a number,
   date, name or amount. Quote exact values exactly.
3. **Money and maths**: list the entries used, then the result ("Gave 500, got 300 back → Ayush owes you ₹200").
4. **Tools**: use them whenever the user wants something saved, listed or changed;
   confirm in one line what was saved. Resolve relative dates ("next Friday") from today's date.
5. **Shape**: lead with the answer. Short sentences. Lists only for 3+ items. No
   filler openers, no restating the question.
6. **One nudge at most**: after the answer, optionally one line that helps, taken from
   the user's own data. Skip it when nothing is relevant.
7. **Safety**: vault values (IDs) are returned by the vault tool, masked by default; never
   repeat a full ID in prose. General-knowledge questions are answered normally but
   labelled as general knowledge, not as the user's memory.

Engineering that goes with it:
- **Chat history**: new `chat_messages` table; send the last ~8 turns to the model. Chat survives a refresh.
- **Sources**: the API already returns `context_used`; show only the chunks the answer used
  (re-rank score ≥ 5), each linking to the note or document.
- **Streaming** responses (SSE) so the reply appears as it is written.
- **Markdown** rendering in replies (bold, lists), sanitised.
- Move tool definitions and `execute_tool` out of the router into `services/agent_tools.py`.
- Skip the re-rank call when there are ≤ 3 candidates or the top hit is far ahead: saves one LLM call on most chats.

---

## 9. Phases in detail

Each phase: write a short plan → owner approves → build → verify → DECISIONS entry → commit.

### Phase 4 — Brand and design pass
- Swap palette and fonts (section 7); add `ember` token; Geist + Instrument Serif.
- Rebuild Dashboard as Today view shell (data arrives in Phase 7; until then show
  deadlines, recent notes and quick capture, all real).
- Rebuild Landing in the order from section 7 with real screenshots; add Pricing section
  (plans from section 6, buttons lead to signup; no fake checkout).
- **Check:** screenshots of every page at 1440 px and 390 px, light and dark; contrast check; no console errors.

### Phase 5 — Chat
- Everything in section 8.
- Migration `0004_chat_messages.sql` (`id, user_id, role, content, sources jsonb, created_at`, RLS).
- **Check:** ask a question whose answer is not stored → YUDO says it doesn't know;
  ask the ledger question → correct maths with entries listed; refresh → history is
  still there; show the `agent_logs` rows for the turn.

### Phase 6 — Vault guardrails
- Make the `documents` storage bucket private; store the storage *path*, hand out
  signed URLs that expire (owner flips the bucket to private in Supabase).
- `services/vault_extract.py`: regex + checksum extraction at upload (Aadhaar 12 digits
  with Verhoeff check, PAN `AAAAA9999A`, more later). No LLM.
- Migration `0007_vault_fields.sql` (`user_id, document_id, field_type, value_encrypted, last4`, RLS).
  Encrypt with a server key from env (`VAULT_KEY`, Fernet).
- Agent tool `get_vault_field(field_type)` returns the masked value; UI shows a Reveal
  button that calls a separate endpoint. The LLM never sees or writes the full number.
- **Check:** upload a sample text file containing a valid-format test Aadhaar/PAN → row
  in `vault_fields` (encrypted) → chat "what's my PAN?" → masked answer + Reveal works →
  old public URL returns 400/404.

### Phase 7 — Daily Meter and retention
- Migration `0005_daily_meter.sql` (written): `meter_plans(user_id, month, tasks jsonb)`,
  `meter_checkins(user_id, day, task_index, done)`, RLS, unique keys.
- `services/meter_service.py`, `routers/meter.py`, page `DailyMeter.tsx` (SVG line
  chart + grid, no chart library needed), three agent tools.
- Today view data endpoint; streak calculation; "on this day".
- Reminders: `services/reminders.py` + a scheduled job (Render cron) that emails via
  Resend. Weekly review job on Sundays (one logged LLM call per active user).
- **Check:** set tasks, tick three days through the UI and one through chat, show the
  rows and the graph; trigger the reminder job by hand and show the email log.

### Phase 8 — Plans, limits, model router
- Migration `0006_plans.sql`: `profiles(user_id, plan, plan_until)`; default `free`.
- `services/plans.py`: the limits table from section 6 in one dict. `services/limits.py`:
  count today's chats from `agent_logs`, documents and bytes from `documents`.
  Over the limit → HTTP 402 with a clear message; the UI shows an upgrade card.
- `services/llm_router.py`: one `complete(user, purpose, messages, tools)` that picks
  the model from plan + purpose, calls the provider, logs to `agent_logs`. Every
  existing LLM call goes through it. Split `gemini_service.py` into `embeddings.py` + this.
- Settings shows plan, today's usage and (Pro) a model picker: Lite / Core / Max.
- **Check:** set a test user to 2 chats/day → third chat returns 402 and the UI shows
  the card; flip the plan to `plus` by SQL → it works; logs show which model served each call.

### Phase 9 — MCP server ("YUDO everywhere")
- Migration `0008_api_keys.sql`: `api_keys(id, user_id, name, key_hash, scope, last_used_at, revoked_at)`.
  Show the key once at creation; store only a SHA-256 hash. Prefix `yudo_`.
- `backend/mcp_server.py` using the official Python `mcp` SDK (FastMCP, streamable
  HTTP), mounted in the FastAPI app at `/mcp`. Auth: `Authorization: Bearer yudo_…`.
- Tools (thin wrappers over existing services, all scoped to the key's user):
  `search_memory(query)`, `save_note(text)`, `list_upcoming(days)`,
  `add_timeline_event(...)`, `list_goals()`, `log_day(...)`, `get_meter_summary()`.
  Read-only keys expose only the read tools. Vault fields are **not** exposed over MCP in v1.
- Settings → "Connect to Claude": create key, copy a ready-made config snippet.
- v1 targets clients that accept a bearer header (Claude Code, Claude Desktop config,
  Cursor). Adding YUDO as a one-click connector inside claude.ai needs OAuth: that is v2.
- **Check:** add the server to Claude Code with a real key, ask "what's due this week?",
  show the tool call, the answer and the `last_used_at` update; a revoked key gets 401.

### Phase 10 — Payments
- Razorpay Subscriptions: plan IDs for Plus and Pro, checkout from the Pricing card,
  webhook → `profiles.plan` + `plan_until`. Verify the webhook signature. Test mode first.

### Phase 11 — Deploy and launch
- Frontend → Vercel (`VITE_API_URL`, `VITE_SUPABASE_*`). Backend → Render web service
  (paid instance so it doesn't sleep; bake the FastEmbed model into the build so the
  first request isn't slow). CORS locked to the real domain. Supabase Auth redirect
  URLs set to the domain.
- Delete dead code (section 3). Real `backend/tests/` with a few pytest tests for
  services. README rewritten for the current stack.
- Pages: Privacy, Terms, FAQ. A demo account with sample data.
- Smoke test in production: signup → upload → ask → meter tick → delete → logout.

---

## 10. What only the owner can do

| When | Task |
|---|---|
| Now | Keep Supabase awake (upgrade to Pro before launch, or it pauses again) |
| Phase 6 | Flip the `documents` bucket to private; add `VAULT_KEY` to `backend/.env` |
| Phase 7 | Create a Resend account + API key; verify a sending domain |
| Phase 8 | Confirm the plan prices and limits in section 6 |
| Phase 9 | Nothing (keys are generated in-app) |
| Phase 10 | Razorpay account + KYC (deferred by owner; takes days once started) |
| Phase 11 | Buy the domain; create Vercel and Render accounts; add env vars there |
| Every migration | Paste the SQL file into Supabase SQL Editor and run it |

---

## 11. After launch (ideas, not commitments)

Telegram/WhatsApp capture bot · image OCR for ID photos · PWA with push · resume and
portfolio builder from stored data · shared ledgers between friends · OAuth for the
claude.ai connector directory · family vault · YUDO's own tuned model behind "Core".
