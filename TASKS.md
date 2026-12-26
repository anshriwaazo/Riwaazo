# TASKS

Generated: 2026-03-26 (local). Source of truth for pending work. Keep updated.

## Status key
- **Done** = implemented and evidenced locally.
- **Pending** = not done.
- **Not verified** = code exists but not proven by real runtime evidence / live run.

## Task table (requested + missed)

| Task | Status | Evidence |
|---|---|---|
| Read REXOIS.md, BOSS.md, AGENTS.md, git log, code before changes | Done | Files read this session: `REXOIS.md`, `BOSS.md`, global `C:\Users\RAJ11\AGENTS.md`, `C:\Users\RAJ11\.config\opencode\AGENTS.md`; `git log --oneline -10` reviewed; relevant code inspected (`research/researcher.py`, `delivery/telegram_client.py`, `main.py`, `core/llm.py`, `boss/apps_script.gs`, `research/qualifier.py`, workflows). |
| Create TASKS.md and keep updated | Done | This file. |
| Phone: Indian landlines formatted with STD code (0522-..., 0141-..., 011-...), mobiles +91, toll-free 1800 without +91 | Done (local) | `research/researcher.py` `_clean_phone/_format_indian_landline`; tests `test_indian_phone_normalization_shalimar_0522_bug` include 0522/011/0141/1800 cases. |
| Phone: check each number appears on source page; reject IDs/dates/prices/non-phone junk | Done (local, partial) | Extractor pulls from source page HTML/tel/JSON-LD/visible text; rejects long IDs (>15 digits), date-like/price-like strings, placeholder numbers (`9999999999` etc.). Raw/corrected report below shows "on source page: yes" for official-page matches. Directory numbers were extracted from their source pages in retest but not manually re-opened one-by-one in browser. |
| Phone: remove duplicates; official numbers first; directory-only numbers separately as "unverified" | Done (local) | `_all_contacts` dedupes by value+source and sorts official before public; Telegram labels `VERIFIED` / `UNVERIFIED (directory/public)`. |
| Phone: show raw text and corrected form for every number from 5-company test | Done | See "Raw/corrected phone report (5-company test)" section below. |
| Lead quality: keep Funtura and other separate brands out | Done (local) | `_source_related_to_company` + `extract_contacts` blocks unrelated public-brand pages; email domain must match company/official domain. Retest: Funtura numbers/emails no longer appear under Lulu Mall Lucknow. |
| Lead quality: fix Lucknow / head office labels | Partially done | Labeling rules improved (Lucknow/head office/general). Some official Lucknow-page numbers still labeled `general` when line lacks city keyword (conservative, not guessed). Needs further context-aware tuning. |
| Lead quality: only real event signals, dated within 45 days | Partially done | `Qualifier.is_stale` enforces 45-day window when date known; added LinkedIn activity-ID date extraction (real Kogta post now detected stale: 2024-08-08, ~870 days old). Undated non-LinkedIn web items still cannot be proven fresh (risk remains). |
| Lead quality: check old Kogta post issue | Done (diagnosed) | `data/memory.json` contains old Kogta LinkedIn post (`activity-7227264070687633408`, 2024-08-08). Memory prevents resend by URL/title; new date extraction marks it stale. Old Sheet row (if any) not changed (no live Sheet access/approval). |
| Lead quality: contact required, decision-maker searched, score with reason, opener citing signal and single-contract GST execution | Pending / Not verified | Researcher searches decision-maker; qualifier prompt still needs review/update for "contact required", score reason, opener citing signal + single-contract GST execution. No LLM live test (no keys). |
| Lead quality: test in a manual GitHub Actions run with Tavily if the key exists. No messages, Sheet or memory changes | Prepared locally, not run | `.github/workflows/leadradar_manual_test.yml` added (`workflow_dispatch`, `LEADRADAR_DRY_RUN=1`, passes `TAVILY_API_KEY` if present, clears Telegram/Sheet secrets, no memory commit). Not dispatched (needs approval/push). No Tavily key in local env. |
| Lead quality: retry queue can survive between runs | Pending | Queue exists at `data/contact_retry_queue.json` (local). GitHub Actions runner filesystem is ephemeral, so local file will NOT survive between runs. Needs approved durable mechanism (Actions cache/artifact or Sheet tab) — not implemented. |
| Stage 1: sourced contact research + single LEADS message | Done (local), Not verified live | Code+tests+local 5-company retest done. No live Telegram/Sheet run. |
| Stage 1: stop old Scout/Researcher report calls | Done (local) | `main.py` no longer calls `send_scout_report`/`send_research_report`. |
| Stage 1: Gemini first, Groq backup | Done (local) | `core/llm.py` provider order Gemini then Groq. |
| Stage 1: score >=5 only | Done (local) | `MIN_LEAD_SCORE=5` in `delivery/telegram_client.py`/`main.py` (lowered per Chairperson OK to capture early-stage Lucknow opportunities; 45-day freshness + phone/contact quality filters intact). |
| Stage 1: update Sheet in place / no duplicates | Implemented, Not verified live | `boss/apps_script.gs` `updateLead_`; `delivery/sheets_client.py` `update_lead_in_place()`. No live Sheet change made. |
| Stage 2: two-way Boss/Leads bots | Pending | Not started. |
| Stage 3: social drafts/approval | Pending | Not started. |
| Stage 4: publishing one platform at a time | Pending | Not started. |
| Later: sponsorships/quotes/payment tracking/event ops/marketing/weekly CEO report | Pending | Not started. |
| Repo is private | Not verified | `git remote -v` shows GitHub repo `anshriwaazo/Riwaazo` but privacy cannot be confirmed without authenticated GitHub check. |
| Unused Gmail secrets and email code | Not verified / risk | `delivery/email_client.py` exists (unused by main flow) and workflows/config may still reference Gmail secrets; not removed. |
| Token in test_conn.yml URL | Fixed locally | `.github/workflows/test_conn.yml` now passes token/chat id via env vars and uses `${TELEGRAM_BOT_TOKEN}` in command. Workflow change not pushed. |

## Missed / discovered unfinished tasks
- Fix `REXOIS.md` status line still says "Awaiting Chairperson OK before Stage 1 code changes" (now outdated after local Stage 1 work).
- `main.py` still appends to Sheet every run (`send_lead_to_sheets`) with no pre-approval gate; conflicts with "no live changes without OK" in supervised runs.
- `data/contact_retry_queue.json` created locally during tests; should be gitignored if kept local.
- `__pycache__` dirs appear in worktree (should not be committed).
- No Tavily integration in code (only manual comparison attempted; keyless blocked). 
- Public-directory phone ownership is weaker than email ownership (phones have no domain).
- Medanta official page yielded no official phone/email in this run; JS-rendered pages may need browser/Crawl4AI (not tested/installed).
- HCL contact is project email on group domain; location label is Lucknow but owner is HCL group — acceptable with source shown.
- Lucknow label sometimes "general" on official Lucknow pages when line lacks city keyword.
- Dedup by normalized number across sources could be stronger (same number appears multiple times with different spacing).

## Raw/corrected phone report (5-company test, official pages fetched 2026-03-26)

### HCL IT City Lucknow — https://hclitcitylucknow.com/contact-us/
| Raw | Corrected | On source page | Decision |
|---|---|---|---|
| `01126444812` (tel: href) | `011-26444812` | yes | kept (official, head office/general Delhi STD) |
| `011 26444812` (visible text, ctx "Tel:") | `011-26444812` | yes | kept (same number) |

### Kogta Financial — https://www.kogta.in/contact/contact-us
| Raw | Corrected | On source page | Decision |
|---|---|---|---|
| (no phone-like raw matches found on this page by current extractor) | - | - | Kogta numbers were found on other official Kogta pages in retest (e.g. +91 1416767067 => 0141-6767067, head office/general). |

### Medanta Hospital Lucknow — https://www.medanta.org/hospitals-near-me/lucknow-hospital
| Raw | Corrected | On source page | Decision |
|---|---|---|---|
| `1068` (tel:) | REJECTED | yes (text exists) | rejected (short emergency extension, not a full phone number) |
| `+91-88-0000-1068` (tel:) | `+91 8800001068` | yes | kept (central helpline, general/head office) |
| `+91-880-000-1068` (tel:) | `+91 8800001068` | yes | kept (same) |
| `+91-88-0000-1068` (visible) | `+91 8800001068` | yes | kept |
| `+91-880-000-1068` (visible) | `+91 8800001068` | yes | kept |
| `05224505050` (JSON-LD telephone) | `0522-4505050` | yes | kept (**Lucknow** landline) |

### Lulu Mall Lucknow — https://www.lucknow.lulumall.in/contact-us/
| Raw | Corrected | On source page | Decision |
|---|---|---|---|
| `0522-3539001` (tel:) | `0522-3539001` | yes | kept (Lucknow landline, official) |
| `0522-2317701` (tel:) | `0522-2317701` | yes | kept (Lucknow landline, official) |
| `0522-3539001` (visible) | `0522-3539001` | yes | kept |
| `0522-2317701` (visible) | `0522-2317701` | yes | kept |

### Shalimar OneWorld — https://shalimar-oneworld.com/
| Raw | Corrected | On source page | Decision |
|---|---|---|---|
| `+918899116767` (tel:) | `+91 8899116767` | yes | kept (mobile, +91) |
| `+915224030444` (tel:) | `0522-4030444` | yes | kept (Lucknow landline, STD code) |
| `+91 522 4030444` (visible) | `0522-4030444` | yes | kept |
| `522 - 4030444` (JSON-LD telephone) | `0522-4030444` | yes | kept (Lucknow landline, STD code) |

## Directory/public numbers seen in retest (unverified, shown separately)
- HCL: `+91 1800200111` (yappe.in, unverified), `+91 7233006759` (infoaboutcompanies.com, unverified).
- Kogta: none extra beyond official.
- Medanta: `0522-4505050` (indianhospitals.org/myupchar/medixindia, Lucknow but unverified); `+91 8377805564`, `+91 8800001068`, `+91 8800303633`, `1800-208-8900` (directory/aggregator, unverified).
- Lulu: `0522-317701`/`0522-3539001` duplicates from lucknowportal (unverified copy), plus Funtura numbers were **excluded** after brand-separation fix.
- Shalimar: `0522-4030444` directory copy (Infobel, unverified).

## Raw/corrected phone update (after toll-free fix)
- `+91 1800200111` (HCL directory raw) => `1800-200-111` (toll-free, no +91). Test added.

## Score threshold update
- Minimum lead score lowered from 7 to 5 (`score >= 5`) per Chairperson instruction before push. Freshness (45-day), Indian phone formatting, and grievance/sales-contact quality filters unchanged.

## Notes
- No push, deploy, messages, or live Sheet/memory changes made.
- `test_conn.yml` still contains token-in-URL pattern (not fixed; workflow change needs approval).
- Tavily not tested with key (no key present); keyless 429.
- Crawl4AI not tested (not installed).
