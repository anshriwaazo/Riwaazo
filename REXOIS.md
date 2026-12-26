# RexOIs — Three Two-Way Telegram Bots (Working Name)

**Working name:** RexOIs (easy to rename → change `REXOIS_NAME` in one config place; no bot usernames are hard-coded in code).
**Company:** Riwaazo Celebrations Private Limited (`riwaazo.com`), Lucknow only for now.
**Chairperson:** The user (sole approver, sole permitted chat ID).
**Status:** Charter + audit + staged plan. **Awaiting Chairperson OK before Stage 1 code changes. Nothing has been deployed, pushed, or changed yet.**

> **Precedence:** This file replaces the bot roles in `BOSS.md` and in `delivery/telegram_client.py`. It also supersedes the old global n8n `AGENTS.md` rules for this project; do **not** apply those n8n workflow rules here without asking. Nothing here weakens or breaks the daily lead pipeline.

---

## 1. The three bots (all two-way, English / Hindi / Hinglish)

All three reply **only** to the Chairperson's chat ID, on the **same** Cloudflare Worker (three webhook paths), using **existing** Telegram bots. No fourth bot is created.

| Bot | Existing token (reused) | Job | Two-way behaviour |
|---|---|---|---|
| **LEADS** | `TELEGRAM_BOT_TOKEN` | One Telegram message **per new lead** with full details; answers questions about any lead | Ask "show lead 3", "what is the phone of X?", "लीड 2 की जानकारी", "needs contact" → replies from the Sheet with sources |
| **BOSS** | `SCOUT_BOT_TOKEN` (current Scout bot) | Takes any business task, uses the other systems, tracks progress, reports back | Any plain-English/Hindi/Hinglish task; breaks into steps, queues long jobs, reports status + what is missing if it cannot complete something |
| **SOCIAL** | `RESEARCHER_BOT_TOKEN` (current Researcher bot) | Content calendar, captions, image posts from the Chairperson's photos or branded templates, scheduling and publishing for personal + company accounts | Draft batches → Chairperson approves a batch once → scheduling/publishing for that batch; where auto-posting is not possible, sends a ready-to-paste post |

**Stop the old reports:** remove the `send_scout_report` and `send_research_report` calls from `main.py`; the old "Chief of Staff" digest is replaced by the LEADS per-lead message. The daily cron (`17 2 * * *`) and the Sheet append stay intact.

### LEADS — exact single-lead message

One message per lead, all missing values literally `"not found"` (never `N/A`, never guessed):

```text
🎯 RIWAAZO LEAD — {company_name} (Score: {score}/10)
📌 Signal: {trigger_summary}
📍 Platform: {LinkedIn | Instagram | Facebook | News | Website}
🔗 Source: {source_url}
👤 Decision-maker: {contact_name} — {contact_role}
🔗 Profile: {direct_profile_link}
📞 Phone: {phone} [Lucknow | head office | general]
✉️ Email: {email} [Lucknow | head office | general]
🌐 Website / contact form: {website_or_form_url}
🏠 Address: {address}
📦 Package: {package}
✍️ Suggested opener: "{outreach_opener}"
📄 Evidence: {source links for each researched field}
➡️ Next step: {only when something is "not found"}
```

Ordering in reports: leads **with phone or email first**; all others grouped under **`needs contact`**.

---

## 2. Audit of what exists right now (2026-12-26)

### Reusable code
| File | Current state | Reuse / change needed |
|---|---|---|
| `boss/worker.js` | Cloudflare Worker: `X-Telegram-Bot-Api-Secret-Token` check, chat-ID check, Gemini → Groq intent + simple-command fallback, GitHub Actions dispatch, Telegram reply. Currently built for **one new** `BOSS_BOT_TOKEN`. | **Reuse as the single Worker** with three routes (`/leads`, `/boss`, `/social`) mapped to `TELEGRAM_BOT_TOKEN`, `SCOUT_BOT_TOKEN`, `RESEARCHER_BOT_TOKEN`. Chat-ID and secret checks kept on all three. No new bot token. |
| `core/llm.py` | Gemini (`gemini-flash-lite-latest`) + Groq backup; 18s Groq pacing (<8,000 TPM). **Audit note:** provider list is built Groq-first, Gemini-second, opposite to `BOSS.md`. | Reuse; fix provider order to Gemini-first / Groq-backup where the brief requires it. Keep 18s Groq pacing. |
| `boss/intent.py` | Gemini → Groq intent with deterministic approval guard + simple-command fallback. Only broad intents (`show_leads`, `help`, `approval_required`, `unknown`). | Extend for three bots + English/Hindi/Hinglish, while keeping the deterministic approval guard first. |
| `boss/minimal_data.py`, `boss/telegram_out.py` | Data minimisation; Chat-ID-locked Telegram sender. | Reuse; make token configurable per bot but chat ID locked to one ID. |
| `.github/workflows/boss.yml` | `workflow_dispatch` with `concurrency: cancel-in-progress: false` (queues instead of dropping). | Extend into one queued RexOIs workflow with job choices per stage. |
| `boss/apps_script.gs` | 14 columns (Source URL appended at end column 14), `ensureHeaders_()` never shifts/deletes columns, `list_leads`, `get_approved`, `mark_sent`, `SHEET_SECRET` check. | Add update-in-place action (Stage 1), then content-calendar + approval tabs (Stage 3). Do not move/delete existing columns. |
| `delivery/sheets_client.py` | `send_lead_to_sheets`, `fetch_leads(limit)`, `fetch_approved_leads`, `mark_row_sent`. | Add `update_lead_in_place()` in Stage 1; reuse `fetch_leads()` for "ask about any lead". |
| `research/qualifier.py`, `config/config.yaml` | Full LLM qualifier; Lucknow only; narrow exclusions (event/wedding planners + government only); hotels, venues, banks, finance, pharma, all sizes accepted; `max_age_days: 45`. | Reuse unchanged. |
| `scouts/web.py`, `scouts/rss.py`, `leadradar/net.py` | Web + RSS signal collection; `Item.source` already carries platform (`web:linkedin`, `web:instagram`, `rss:...`). | Reuse; map source → `LinkedIn / Instagram / Facebook / News / Website` for the LEADS message. |
| `delivery/telegram_client.py`, `main.py` | **One-way** reports: Scout (count + 5 titles), Researcher (company/score/contact/LinkedIn in one message), Chief of Staff (one message per lead, no phone/email/address/evidence). | Replace the report calls with the LEADS single-lead message; stop Scout + Researcher reports. |

### Gaps / risks found
1. **Contact research is not source-backed.** `research/researcher.py` scrapes raw HTML with no source URLs, no `Lucknow / head office / general` labels, no address, and **invents a LinkedIn people-search URL plus fake labels** (`"{target} Team (Direct LinkedIn Search)"`, `"Click link to message Founder / HR"`). This violates the honesty rule and must be replaced in Stage 1.
2. **No update-in-place in Sheets.** `main.py` always appends. Re-researching a Sheet lead would create duplicates until `updateLead_` is added with company-name/row matching.
3. **DDGS search is flaky locally.** `backend="yahoo,duckduckgo"` and DDG HTML endpoints regularly return `No results found.` / HTTP 202 with zero links; `backend="api"` works intermittently. Stage 1 needs retry + backoff + a retry-later queue that reports skipped leads honestly. Direct official-site fetches work for many sites.
4. **LLM provider order mismatch** in `core/llm.py` (Groq first vs Gemini primary). Fix in Stage 1/2.
5. **Secret hygiene:** `test_conn.yml` interpolates `secrets.TELEGRAM_BOT_TOKEN` into a shell `curl` URL; GitHub masks secrets, but prefer env-var expansion. Keys stay only in Cloudflare secrets, GitHub Actions secrets, and Apps Script script properties — never in chat or files.
6. **No existing social/content code.** Stage 3 starts from a new `social/` module plus Sheets tabs.

### Free platform API check (official docs, checked 2026-12-26)
| Platform / account type | Free official API auto-post? | What is needed | Limits / fallback |
|---|---|---|---|
| **Facebook Page** (company) | **Yes** — Pages API `POST /{page-id}/feed`, `pages_manage_posts`, `published=false` for scheduled posts | Meta app + App Review for extended permissions, Page access token | Free, no per-call fee. **Pages only** — no personal Facebook profile API, no groups. |
| **Instagram Business / Creator** (company) | **Yes** — Graph API Content Publishing (`/{IG_ID}/media` → `/media_publish`) | Professional account (not personal), `instagram_content_publish`, Meta app + App Review, Page Publishing Authorization if required, JPEG image, publicly accessible `image_url` | Free. 100 API-published posts / 24h moving window; no direct future-schedule endpoint (publish queued job within container's 24h expiry). Basic Display API for personal accounts is shut down. |
| **Instagram personal / Facebook personal profile** | **No** official API | — | Send **ready-to-paste** post (caption + image) to Telegram. No passwords, no browser automation. |
| **LinkedIn Company Page** (company) | **Yes** — Posts API `POST /rest/posts` with `w_organization_social` | Approved Community Management / Marketing app + OAuth; member must be `ADMINISTRATOR`, `CONTENT_ADMIN` or `DIRECT_SPONSORED_CONTENT_POSTER` | Free, access by review, not purchase. Native LinkedIn scheduler also available. |
| **LinkedIn personal profile** | **Yes** — Share on LinkedIn (`w_member_social`), **self-serve** (no LinkedIn app review needed; only the company page scope needs approval) | Self-serve OAuth with `w_member_social`; app review only required for `w_organization_social` | Free; native scheduler available. |
| **Video / Reels** | Technically supported on IG/FB/LinkedIn | — | **Out of scope** — optional later module per brief. |

Sources: [Meta Instagram Content Publishing](https://developers.facebook.com/docs/instagram-platform/content-publishing), [Meta Pages API](https://developers.facebook.com/documentation/pages-api), [LinkedIn Posts API](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/posts-api?view=li-lms-2026-10).

---

## 3. Safety rules (apply to every stage)

- Reply **only** to the Chairperson's `TELEGRAM_CHAT_ID`; verify the webhook secret token on every request; ignore group chats and other chats silently.
- **Approval model:** by default the Chairperson approves a **batch of posts once**, and only that approved batch publishes on schedule. A new batch needs a new approval. Never publish outside an approved batch.
- Never invent clients, photos, testimonials, contacts, prices, results, or completed work. Every researched detail needs a source link; label `Lucknow`, `head office`, or `general`; write `"not found"` + suggested next step when nothing is found.
- **Never message prospects.** Drafts only; `delivery/email_client.py` stays unused.
- Ask before **spending, deleting, publishing, sending anything outside this chat, signing, or changing existing records**.
- Legal/tax/GST drafts carry a "have a qualified professional check this" note.
- Keys only in secret stores (Cloudflare Worker secrets, GitHub Actions secrets, Apps Script script properties); never in chat, code, or commits.
- Free services only; when a limit or block is hit, **queue the work** (GitHub Actions `concurrency: cancel-in-progress: false` / retry-later queue), tell the Chairperson plainly what was queued or skipped, and never silently drop a request.
- Report failures plainly: what failed, why, what was not done.

### Secret placement (no `GITHUB_` prefixed secrets)
**Cloudflare Worker** (`wrangler secret put <NAME>`): `REXOIS_WEBHOOK_SECRET`, `TELEGRAM_CHAT_ID`, `TELEGRAM_BOT_TOKEN` (LEADS), `SCOUT_BOT_TOKEN` (BOSS), `RESEARCHER_BOT_TOKEN` (SOCIAL), `REXOIS_DISPATCH_TOKEN`, `REXOIS_REPO`, `GEMINI_API_KEY`, `GROQ_API_KEY`.
**GitHub Actions** (`.github/workflows/rexois.yml`): `TELEGRAM_BOT_TOKEN`, `SCOUT_BOT_TOKEN`, `RESEARCHER_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `SHEET_WEBHOOK_URL`, `SHEET_SECRET` (or `WEBHOOK_SECRET`), `GEMINI_API_KEY`, `GROQ_API_KEY`.
`BOSS_BOT_TOKEN`, `BOSS_DISPATCH_TOKEN`, `BOSS_WEBHOOK_SECRET`, `BOSS_CHAT_ID`, `BOSS_REPO` are retired (no new Boss bot). Existing pipeline secrets stay as they are.

---

## 4. Staged plan — test and stop after each stage

### Stage 1 — Finish Stage A contact research + single LEADS message
**Scope:** Sourced contact research on existing Sheet leads (no duplicates), plus the one-message-per-lead LEADS format. Stop old Scout + Researcher reports.
- Replace `research/researcher.py` with sourced research: official website first (`contact`, `about`, `team`, `careers` links discovered from the homepage), then free public sources (directories, press releases, branch/office pages). Search via DDGS with retry/backoff + fallback; blocked searches go into a retry-later queue and are reported honestly.
- Capture: Lucknow office phone/email (label `Lucknow`), head-office phone/email (label `head office`), website contact form URL, address, decision-maker name + role + **direct** profile link, each with a **source URL**; location label `general` only when location cannot be determined. No guessing, no constructed search URLs as "profile links".
- `"not found"` + concrete next step for any missing field. Telegram listing: leads with phone/email first, others under `needs contact`.
- Sheet: add `updateLead_` / `findLead_` to `boss/apps_script.gs` and `update_lead_in_place()` to `delivery/sheets_client.py`; re-research updates the **same row**, never appends a duplicate; keep all 14 columns in place. Add explicit approval gate before any live Sheet row changes.
- LEADS bot (`TELEGRAM_BOT_TOKEN`): replace `send_executive_brief` with the per-lead message template above; remove `send_scout_report` and `send_research_report` calls from `main.py` and leave the cron intact.
- Fix `core/llm.py` provider order to Gemini-first / Groq-backup (done).
- **Only score 7 or more** is sent (`MIN_LEAD_SCORE = 7` enforced in `main.py` and `format_lead_message`); each contact shows the exact page URL it came from. If local search is blocked, say so — never fill gaps with sample data.
- **Test:** unit tests + **3 real Lucknow leads** with real fetched sources; show the exact 3 Telegram messages in chat. No push, deploy, live Telegram sends, or live Sheet changes without approval. **Stop.**

### Stage 2 — Two-way chat for BOSS and LEADS
**Scope:** Extend `boss/worker.js` into one Worker with three verified routes; BOSS uses `SCOUT_BOT_TOKEN`, LEADS uses `TELEGRAM_BOT_TOKEN`.
- Gemini (`gemini-flash-lite-latest`) → Groq backup → simple-command fallback, English/Hindi/Hinglish, deterministic approval guard first.
- LEADS: "ask about any lead" → read Sheet via `fetch_leads` / row lookup, answer from real data with source links and `"not found"` for gaps.
- BOSS: any business task → task tracker (queued / in progress / done / blocked), uses existing systems (Sheet, scouts, qualifier, research), reports back; partial completion states what was done and what is missing.
- Queued jobs in GitHub Actions (`cancel-in-progress: false`); replies only to Chairperson chat ID.
- **Test:** mocked webhook + intent + multi-turn chat + task tracking; live test only with Chairperson OK. **Stop.**

### Stage 3 — SOCIAL drafts and approval
**Scope:** `RESEARCHER_BOT_TOKEN` bot becomes SOCIAL; content calendar, captions, image posts using the Chairperson's photos (sent via Telegram `file_id` / photo download) or branded templates.
- New `social/` module + Sheets tabs `Content Calendar` and `Post Approvals`; drafts only by default.
- Batch approval: show full batch (platform, account, caption, image, scheduled time) → Chairperson approves that batch once → status `APPROVED` for that batch only.
- Ready-to-paste output whenever a platform/account has no official API.
- No invented clients, photos, or testimonials; use only supplied photos or explicitly labelled branded templates.
- **Test:** calendar/caption/image-selection/approval flow with sample supplied images. No publishing. **Stop.**

### Stage 4 — Publishing, one platform at a time
**Scope:** Official-API publishing for approved batches, one platform at a time, in this order (easiest approval first):
1. **Facebook Page** (company) — Pages API `pages_manage_posts`.
2. **Instagram Business/Creator** (company) — Content Publishing API, JPEG, 100 posts/24h, queue with container expiry check.
3. **LinkedIn Company Page** — Posts API `w_organization_social`.
4. LinkedIn personal (`w_member_social`, self-serve) and personal-account ready-to-paste handling; video/reels optional later.

Company-page / professional-account API scopes require their own OAuth app approval and secret placement; until approved, that platform stays in ready-to-paste mode. Rate limits and API failures queue + report, never silently drop. **Test and stop after each platform.**

---

## 5. Current state

- `REXOIS.md` written (this file). `BOSS.md` kept for history but **superseded** for bot roles.
- **Stage 1 implemented locally and tested** (unit tests + 3 real Lucknow leads with real public pages; exact messages shown in chat). Government domains and known directories are never treated as official sites; when official sites return HTTP 403 or free search is blocked, the message says so plainly.
- **Nothing pushed, deployed, sent to Telegram, or written to the live Sheet.** Awaiting Chairperson OK before Stage 2.
