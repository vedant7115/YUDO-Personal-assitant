# YUDO — Launch Roadmap

Positioning: **a personal second brain you can trust.** Store documents, notes, events,
goals and daily progress; ask YUDO in plain language; get answers with sources,
never invented ones. Wedge audience: students and early-career job-seekers
(placement season: tests, interviews, certificates, deadlines).

## Launch scope (v1 public beta, 72-hour push)

| Phase | What | Why it's in v1 | Estimate |
|---|---|---|---|
| 3 | **Honest & polished**: remove or wire every fake button/stat, responsive layout (mobile bottom nav), design system (tokens, type, components), plain-language copy, page title/favicon | A launch with fake buttons or a broken phone layout loses trust on first click | ~1 day |
| 4 | **Vault guardrails**: private storage + signed URLs, deterministic ID extraction (Aadhaar with Verhoeff check, PAN regex) into encrypted `vault_fields`, masked values with Reveal, every answer cites its source, "not stored" instead of guessing | The core promise: exact facts from your data without hallucination | ~1 day |
| 5 | **Daily Meter**: up to 10 tasks per month, daily check-ins, monthly line graph + 10×30 grid, streaks; chat tools `set_month_tasks`, `log_day`, `get_meter_summary` | A daily reason to open the app; zero LLM cost per tick | ~0.5 day |
| — | **Ship**: deploy frontend (Vercel) + backend (Render), env vars, CORS locked to the domain, Supabase on a plan that doesn't auto-pause, smoke test in production | Can't launch from localhost | ~0.5 day |

Free-tier limits (part of Phase 4/5): 20 chats/day, 100 MB storage, enforced from `agent_logs`.

## After launch

| Phase | What |
|---|---|
| 6 | **Cost router**: one `llm_router` service with a model registry (provider, model, price, plan). Small model for simple turns, big model only when needed, skip re-rank when the top hit is clear, cache repeat questions. Paid tiers unlock stronger models; optional bring-your-own-key (stored encrypted). |
| 7 | **Mobile**: PWA (installable, push reminders), then a Telegram/WhatsApp bot ("send a photo of your certificate", "what's my PAN?"), then Expo app (camera scan, share sheet, Daily Meter widget). |
| 8 | **Growth**: demo account with sample data, waitlist with referrals, Pricing/Privacy/FAQ pages, Product Hunt, college ambassadors. |
| 9–10 | Resume builder and portfolio builder from stored data (existing roadmap in `phases.md`). |

## Cost model (free tier)
- Embeddings: local FastEmbed, $0.
- Deterministic paths (Daily Meter ticks, vault lookups, list views): no LLM call.
- Typical free user ≈ 5 chats/day ≈ **$0.05/month** in LLM spend at current Groq pricing.

## Design direction
One accent colour, light + dark tokens, two typefaces on a fixed scale, a small
component set used everywhere, plain copy, motion only where it means something.
Keep the 3D-head hero as the single brand moment; the app itself is calm and fast.
