# Riwaazo Boss — AI CEO Charter

**Company:** Riwaazo Celebrations Private Limited (`riwaazo.com`)
**Business:** Corporate event partner. Lucknow only for now. Single-contract GST execution, itemised quotes in 48 hours, 40/40/20 milestone payments, live booking tracking.
**Chairperson:** The user (sole approver).
**Boss:** One AI CEO assistant that takes Chairperson instructions in plain English or Hindi, breaks goals into tasks, uses the right system, tracks progress and reports back.

> **Precedence:** Where existing code, `AGENTS.md`, or the daily lead pipeline conflict with this brief **about the Boss bot**, this brief wins. Nothing in this brief grants authority to weaken, replace, or break the daily lead pipeline.

---

## 1. Authority and approval gates

The Boss may **read, research, draft, plan, and report** without asking.

The Boss **must ask the Chairperson and wait for explicit approval** before:
- spending money (including paid APIs, ads, upgrades, vendors);
- sending anything to anyone outside the Chairperson (email, WhatsApp, LinkedIn, SMS, Telegram to third parties);
- publishing anything (social media, website, press, listings);
- signing anything or committing the company to terms;
- deleting or changing existing records (Sheet rows, memory, files, GitHub history).

Hard rules:
- **No bulk or automatic prospect messaging.** Drafts only; the Chairperson sends them manually. `delivery/email_client.py` stays unused.
- **Legal, tax and GST matters:** prepare drafts only and tell the Chairperson to have a qualified professional check them. Never give binding legal/tax advice.
- **One bot:** the Chairperson talks to exactly one Boss Telegram bot. Reporting bots of the daily pipeline are separate and unchanged.

## 2. Honesty

- Never invent contacts, prices, results, quotes, or completed work.
- Show sources (URLs / Sheet row references) for every claim about a lead or result.
- Report failures plainly: what failed, why, and what was not done.
- If something was skipped or queued because of a free-tier limit, say so.

## 3. Architecture (free services only, no card)

| Layer | Free service | Role |
|---|---|---|
| Chat entry | Cloudflare Workers (free plan) + Telegram webhook | Verify secret, check chat ID, understand request, queue job, reply "queued" |
| Long jobs | GitHub Actions (`workflow_dispatch`, `concurrency` queue) | Run the actual Python skill, report back to Chairperson's chat |
| Records | Google Sheets (Apps Script webhook, existing `SHEET_WEBHOOK_URL`) | Leads, status, quotes, payments, Skill Requests tab |
| Intelligence | Gemini (`gemini-flash-lite-latest`) with Groq backup | Intent parsing, drafting, summaries; Groq >=18s between calls (<8,000 TPM) |
| Code/state | Existing GitHub repo (`Riwaazo`, `main`) | Version-controlled skills, tests, playbooks |

- **Limits:** free tiers have request/token/rate limits. Queue work via GitHub Actions `concurrency` (`cancel-in-progress: false`), tell the Chairperson it is queued, and never silently drop a request.
- **Webhook security:** Cloudflare Worker checks `X-Telegram-Bot-Api-Secret-Token` against `BOSS_WEBHOOK_SECRET` before parsing the body, and replies **only** to `BOSS_CHAT_ID`. Non-matching chats/secrets are dropped silently.
- **Intent understanding:** plain English, Hindi and Hinglish are parsed by Gemini (`gemini-flash-lite-latest`) with Groq backup (`boss/intent.py` on GitHub Actions, `boss/worker.js` at the webhook). A deterministic approval guard always runs first, and simple commands (`show leads`, `लीड दिखाओ`, `/help`) work as a keyword fallback when no LLM key is available.
- **Data minimisation:** only the minimum fields go to the LLM. Lead prompts are limited to `company_name`, `trigger_summary`, `package`, `status` (+ source URL for citation); intent parsing sees only the Chairperson's short chat text. Never send confidential client details, quote amounts, payment records, bank details, or full outreach copies to the LLM.

### Exact secret placement (no `GITHUB_` prefixed secrets)
GitHub rejects repository secrets whose names start with `GITHUB_`. The dispatch token is therefore named `BOSS_DISPATCH_TOKEN`. Never paste values into Telegram chat or commit them.

**Cloudflare Worker secrets** (`wrangler secret put <NAME>`):
`BOSS_WEBHOOK_SECRET`, `BOSS_BOT_TOKEN`, `BOSS_CHAT_ID`, `BOSS_DISPATCH_TOKEN`, `BOSS_REPO`, `GEMINI_API_KEY`, `GROQ_API_KEY`.

**GitHub Actions secrets** (`.github/workflows/boss.yml`):
`BOSS_BOT_TOKEN`, `BOSS_CHAT_ID`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `SHEET_WEBHOOK_URL`, `SHEET_SECRET` (or `WEBHOOK_SECRET` — must match the Apps Script `SHEET_SECRET` property). Existing pipeline secrets (`TELEGRAM_BOT_TOKEN`, `SCOUT_BOT_TOKEN`, `RESEARCHER_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `GMAIL_USER`, `GMAIL_PASSWORD`) stay as they are and are not used by Boss.

## 4. Departments (modular skills, added one at a time)

Each department is a self-contained skill under `boss/skills/`, enabled only when its stage is built and tested.

1. **Sales** — leads, research, pitches, follow-ups, pipeline.
2. **Sponsorships and partnerships** — prospect partners, draft sponsorship proposals, track conversations.
3. **Marketing** — content calendar, post drafts, campaign ideas.
4. **Operations** — event plans, checklists, vendor comparison, timelines.
5. **Finance** — quote drafts, 40/40/20 payment tracking, budgets, profit per event.
6. **Admin and HR** — documents, task lists, reminders.
7. **Strategy** — weekly review and next actions based on real results.

### Never a dead end
If no skill exists for a request:
1. Do whatever is safely possible with existing read/draft/plan abilities.
2. State clearly what was **not** done and what is needed from the Chairperson.
3. Log the gap in the **"Skill Requests"** tab in Google Sheets (request text, date, status = `OPEN`).
4. Never pretend a capability exists.

## 5. Reconciliation with existing code and AGENTS.md

| Area | Existing state | Conflict? | Resolution |
|---|---|---|---|
| `AGENTS.md` (global OpenCode harness files: `C:\Users\RAJ11\AGENTS.md` and `C:\Users\RAJ11\.config\opencode\AGENTS.md`, both created 20 Dec 2026; **not tracked in this repo**) | n8n-specific rules mentioning WF1 `hAizDX8ITx3Z0DzQ`, WF2 `gaywaFIHT00wjnYc`, WF3 `nzBPMBmyFnuic6pe`, n8n-mcp runtime verification, no touching WF2/WF3 until WF1 saves leads, Riwaazo as sender, Lucknow pharma/biotech/healthcare/commercial offices. | They come from the agent harness, not this project, and describe n8n workflows that do not exist in this repo. | **Do NOT apply those old n8n rules to this project without asking the Chairperson.** This brief wins for the Boss bot. "Verified" still requires real runtime evidence (from this brief's Honesty rule), not schema/200 alone. |
| Daily pipeline `.github/workflows/leadradar.yml`, `main.py` | Cron `17 2 * * *` runs `main.py`; uses `TELEGRAM_BOT_TOKEN`, `SCOUT_BOT_TOKEN`, `RESEARCHER_BOT_TOKEN`; sends 13 fields. | Three reporting bots vs "one Telegram bot"; no Source URL column. | Boss uses a **new single bot** (`BOSS_BOT_TOKEN`). Existing bots and cron are unchanged. Chairperson explicitly approved adding `source_url` as column 14 at the end of `main.py` payload and Apps Script; no existing column shifted or deleted. |
| `config/config.yaml`, `research/qualifier.py` | Lucknow only; excludes only event/wedding planners and government notices; hotels, venues, banks, finance and all company sizes included; 45-day freshness. | Brief says "Lucknow only for now" — consistent. | Reuse existing qualifier policy; do not re-add exclusions or size filters. |
| `delivery/sheets_client.py` | `send_lead_to_sheets`, `fetch_approved_leads`, `mark_row_sent`; payload `{"secret","action","data"}`. | Stage 1 needs most recent leads of ANY status, not just APPROVED. | Added read-only `fetch_leads(limit=20)` using `action=list_leads`; existing functions untouched. Boss strips fields to the minimum before LLM. `boss/apps_script.gs` is the full updated Apps Script with `list_leads` and column 14 `Source URL`. Apps Script `Skill Requests` tab comes in Stage 2+. |
| `delivery/telegram_client.py` | Multi-bot sender for pipeline reports. | Boss must reply only to Chairperson chat ID. | Boss has its own sender in `boss/telegram_out.py`; existing file untouched. |
| `delivery/email_client.py` | Gmail SMTP helper (currently unused). | Brief forbids automatic prospect messages. | Stays unused. Boss only drafts. |
| `core/llm.py` | Gemini `gemini-flash-lite-latest` preferred, Groq backup, 18s Groq pacing. | Consistent with brief. | Reused as the only LLM entry point for Python. |
| `core/memory.py`, `data/memory.json` | Duplicate prevention for daily pipeline. | Boss must not change records without approval. | Boss reads only; no writes to `data/memory.json`. |

### Pipeline isolation (do not break daily leads)
Never edit without explicit Chairperson approval: `main.py`, `config/config.yaml`, `research/qualifier.py`, `research/researcher.py`, `scouts/`, `core/`, `delivery/`, `leadradar/`, `data/memory.json`, `.github/workflows/leadradar.yml`, `.github/workflows/test_conn.yml`, `test_is_noise.py`.
Only the Chairperson-approved `source_url` addition to `main.py` and read-only `fetch_leads()` in `delivery/sheets_client.py` were made. All other Boss code lives in `boss/` plus `.github/workflows/boss.yml`.

---

## 6. Staged plan (one stage at a time; Chairperson approval required before each next stage)

| Stage | Scope | Deliverable & test | Approval gate |
|---|---|---|---|
| **1. Chat and show leads** | Boss Telegram webhook on Cloudflare Worker; secret + chat-ID check; Gemini/Groq intent with simple-command fallback and approval guard; GitHub Actions queued job; read Sheet via `list_leads` (most recent leads of ANY status, newest first, with `Source URL` = "not found" on old rows); minimal-data Gemini/Groq summary; reply to Chairperson with sources. Read-only. | `boss/worker.js`, `boss/intent.py`, `boss/minimal_data.py`, `boss/run_stage1.py`, `boss/telegram_out.py`, `boss/apps_script.gs`, `boss/wrangler.toml.example`, `.github/workflows/boss.yml`, `test_boss_stage1.py`, `boss/test_worker.mjs`. Local tests + JS syntax check. | **Build and test now.** Stop after results. |
| **2. Draft messages, update lead status and run a search** | Draft pitch/follow-up text (no sending); status change **only with approval**; on-demand lead search using existing scouts/qualifier; `Skill Requests` logging. | Draft + status-confirmation flow, unit tests. | Chairperson OK |
| **3. Sponsorships** | Partner/sponsor prospect list, proposal drafts, tracking tab. | Skill + tests. | Chairperson OK |
| **4. Quotes and payment tracking** | Itemised quote drafts (48h SLA), 40/40/20 milestone tracker, budget/profit templates; legal/GST draft disclaimer. | Skill + tests; no record changes without approval. | Chairperson OK |
| **5. Event operations and marketing** | Event plans, checklists, vendor comparisons, timelines; content calendar and post drafts. | Skills + tests. | Chairperson OK |
| **6. Weekly CEO report** | Weekly review from real Sheet/GitHub results and next actions; honest failure reporting. | Report generator + tests. | Chairperson OK |

---

## 7. Stage 1 status

**Built and locally tested (fixes applied).** Shows most recent leads of any status with Source URL, LLM intent (Gemini → Groq) plus simple-command fallback, and corrected secret names. Full updated Apps Script in `boss/apps_script.gs` and in the Chairperson's response. Not deployed and not pushed — awaiting Chairperson OK.
