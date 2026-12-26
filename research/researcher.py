"""Stage A sourced contact research for Lucknow businesses (RexOIs).

Rules enforced here:
- Every phone, email, address, website and decision-maker carries the exact
  public page URL it came from (`source_page`).
- Every contact is labelled `Lucknow`, `head office` or `general`.
- Nothing is guessed or constructed: no invented emails, no LinkedIn people
  search URLs passed off as profiles, no sample contacts.
- When free search is blocked, the reason is reported and the lead is queued
  in `research/contact_queue.py` for retry later.

Attribution: some extraction ideas (tel:/JSON-LD extraction, email deobfuscation,
same-brand filtering, role/legal-email ranking) were adapted from
bgdnkor/b2b-contact-enricher (MIT License, Copyright (c) 2026 bgdnkor).
Reimplemented for RexOIs with Lucknow/head-office labeling, source-page proof,
Indian-number handling, and unverified-directory rules.
"""

from __future__ import annotations

import html as html_lib
import json
import logging
import re
import time
import urllib.parse
from pathlib import Path
from typing import Any

import requests
from ddgs import DDGS

from leadradar.models import Item
from research.contact_queue import enqueue as enqueue_retry

QUEUE_PATH = Path("data/contact_retry_queue.json")

log = logging.getLogger("leadradar")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept-Language": "en-IN,en;q=0.9",
}

BAD_EMAIL_DOMAINS = (
    "sentry", "wix", "example", "domain.com", "email.com", "schema.org",
    ".png", ".jpg", ".jpeg", ".svg", ".webp", ".gif", "wordpress", "cloudflare",
    "sentry.io", "w3.org", "jquery", "bootstrap", "googleapis.com", "gstatic.com",
)
SKIP_DOMAINS = (
    "linkedin.com", "instagram.com", "facebook.com", "twitter.com", "x.com",
    "youtube.com", "zaubacorp.com", "tofler.in", "pinterest.com", "tiktok.com",
)
# Government domains are excluded (government notices are out of scope).
GOV_DOMAINS = (".gov.in", ".gov", "nic.in", ".mil.in", ".gov.uk")
# Known public directories/listings — always secondary evidence, never "official".
DIRECTORY_DOMAINS = (
    "justdial.com", "sulekha.com", "indiamart.com", "tradeindia.com", "exportersindia.com",
    "hotellucknow.net", "helptravelindia.com", "thetripguide.in", "hotelassociationofindia.com",
    "tripadvisor.", "makemytrip.com", "goibibo.com", "booking.com", "agoda.com", "ixigo.com",
    "holidify.com", "thrillophilia.com", "cleartrip.com", "yatra.com", "mappls.com",
    "yellowpages.", "cybo.com", "dnb.com", "crunchbase.com", "tracxn.com", "ambitionbox.com",
    "glassdoor.", "indeed.", "naukri.com", "zaubacorp.com", "tofler.in", "wikipedia.org",
    "indianhospitals.org", "asklaila.com", "fundoodata.com",
)
CONTACT_PATH_HINTS = (
    "contact", "about", "team", "career", "location", "branch", "office",
    "reach-us", "grievance", "leadership", "management", "who-we-are",
)
LUCKNOW_HINTS = (
    "lucknow", "gomti nagar", "vibhuti khand", "indira nagar", "hazratganj",
    "shaheed path", "vipin khand", "aliganj", "sultanpur road", "226001",
    "226002", "226010", "226011", "226012", "226024",
)
ADDRESS_HINTS = (
    "road", "rd", "khand", "nagar", "marg", "sector", "plot", "floor", "street",
    "chowk", "bypass", "vihar", "colony", "2260", "2261", "near ", "opp.",
    "tower", "building", "block", "phase",
)
ADDRESS_EXCLUDE = (
    "why lucknow", "car loan", "more hotels", "places to visit", "hotels in lucknow",
    "lucknow jobs", "lucknow branch", "copyright", "all rights",
)
HEAD_OFFICE_HINTS = ("head office", "registered office", "corporate office", "headquarters", "ho:", "h.o.")
ROLE_HINTS = (
    "founder", "co-founder", "ceo", "managing director", "director", "chairman",
    "president", "vice president", "head of", "hr head", "hr manager", "general manager",
    "branch manager", "proprietor", "owner", "partner", "manager",
)
NAME_STOP_WORDS = set(ROLE_HINTS) | {
    "chairman", "emeritus", "partner", "partners", "contact", "office",
    "registered", "grievance", "officer", "head", "team", "management",
    "leadership", "lucknow", "india", "limited", "private", "company",
    "directions", "details", "information", "services", "customer", "care",
}

# Never use these as sales outreach contacts.
BLOCKED_EMAIL_LOCALS = {
    "grievance", "complaints", "complaint", "nodal", "nodalofficer", "ombudsman",
    "legal", "privacy", "dpo", "gdpr", "compliance", "abuse", "copyright", "dmca",
    "noreply", "no-reply", "donotreply", "do-not-reply", "mailer-daemon", "postmaster",
    "webmaster", "careers", "career", "jobs", "hr", "recruitment", "resume",
}
BLOCKED_EMAIL_SUBSTR = (
    "grievance", "complaint", "nodal", "legal", "privacy", "dpo", "compliance",
    "noreply", "no-reply", "donotreply", "career", "recruit", "resume", "job",
)

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
# Indian-first phone patterns (default region IN). Also accepts explicit +country.
PHONE_RE = re.compile(
    r"(?<!\d)(?:\+91|91)[\-\s]{0,3}(?:\d[\-\s]?){9,11}(?!\d)"
    r"|(?<!\d)0\d{2,4}[\-\s]{0,3}\d{6,8}(?!\d)"
    r"|(?<!\d)[6-9]\d{9}(?!\d)"
    r"|(?<!\d)1800[\-\s]?\d{3}[\-\s]?\d{3,4}(?!\d)"
    r"|(?<!\d)(?:\+?\d{1,3}[\-\s])(?:\(?\d{2,5}\)?[\-\s]?){2,4}\d{2,4}(?!\d)"
)
LINKEDIN_PERSON_RE = re.compile(r"https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9\-_%.]+/?", re.I)
TEL_HREF_RE = re.compile(r"""href=["']tel:([^"'>\s]+)""", re.I)
MAILTO_HREF_RE = re.compile(r"""href=["']mailto:([^"'?>\s]+)""", re.I)
JSONLD_SCRIPT_RE = re.compile(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.I | re.S)

LABEL_RANK = {"Lucknow": 0, "head office": 1, "general": 2}
ORIGIN_RANK = {"official": 0, "public": 1}


def _deobfuscate(text: str) -> str:
    """Decode common email/phone obfuscation. No guessing, only decoding."""
    t = html_lib.unescape(text)
    # unicode escapes like \u0040 or u0040 in JSON-LD/script blobs
    t = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), t)
    t = re.sub(r"(?<![a-zA-Z0-9])u00([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), t)
    t = re.sub(r"%([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), t)
    t = t.replace("&#64;", "@").replace("&#46;", ".").replace("&#43;", "+")
    t = re.sub(r"\s*\[at\]\s*|\s*\(at\)\s*|\s+at\s+", "@", t, flags=re.I)
    t = re.sub(r"\s*\[dot\]\s*|\s*\(dot\)\s*|\s+dot\s+", ".", t, flags=re.I)
    return t


def visible_text(page_html: str) -> str:
    """Readable text with scripts/styles/JSON-LD removed (no false positives)."""
    cleaned = re.sub(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", page_html, flags=re.S | re.I)
    cleaned = re.sub(r"<[^>]+>", "\n", cleaned)
    cleaned = _deobfuscate(cleaned)
    cleaned = re.sub(r"[ \t\r\xa0]+", " ", cleaned)
    cleaned = re.sub(r"\n\s*\n+", "\n", cleaned)
    return cleaned.strip()

def classify_location(context: str) -> str:
    low = (context or "").lower()
    if any(h in low for h in LUCKNOW_HINTS):
        return "Lucknow"
    if any(h in low for h in HEAD_OFFICE_HINTS):
        return "head office"
    return "general"


def _context_lines(text: str, index: int) -> tuple[str, str]:
    """Return (current_line, previous_line) around a match."""
    start = text.rfind("\n", 0, index) + 1
    end = text.find("\n", index)
    current = text[start: end if end != -1 else len(text)]
    prev = ""
    if start > 1:
        prev_start = text.rfind("\n", 0, start - 1)
        prev = text[max(0, prev_start + 1): start - 1]
    return re.sub(r"\s+", " ", current).strip(), re.sub(r"\s+", " ", prev).strip()


def classify_location_context(current: str, previous: str = "") -> str:
    """Label a contact using its own line and, for bare values, the heading above."""
    low = (current or "").lower()
    prev = (previous or "").lower()
    if any(h in low for h in LUCKNOW_HINTS):
        return "Lucknow"
    if any(h in low for h in HEAD_OFFICE_HINTS):
        return "head office"
    if any(h in prev for h in HEAD_OFFICE_HINTS) and not any(h in prev for h in LUCKNOW_HINTS):
        return "head office"
    if any(h in prev for h in LUCKNOW_HINTS) and not any(h in prev for h in HEAD_OFFICE_HINTS):
        return "Lucknow"
    return "general"


def _is_directory(url: str) -> bool:
    host = urllib.parse.urlparse((url or "").lower()).netloc
    return any(d in host for d in DIRECTORY_DOMAINS)


def _is_government(url: str) -> bool:
    host = urllib.parse.urlparse((url or "").lower()).netloc
    return any(d in host for d in GOV_DOMAINS)


def company_tokens(company: str) -> list[str]:
    return [
        t for t in re.split(r"[^a-z0-9]+", (company or "").lower())
        if len(t) >= 3 and t not in {
            "private", "limited", "ltd", "pvt", "lucknow", "india", "the", "and",
            "hotel", "hotels", "hospital", "hospitals", "mall", "group", "company",
            "services", "solutions", "financial", "finance",
        }
    ]


def _is_same_brand_domain(domain: str, company: str) -> bool:
    host = (domain or "").lower().replace("www.", "")
    core = host.split(".")[0]
    tokens = company_tokens(company)
    if not tokens:
        return True
    return any(core.startswith(t) or t in core.split("-") or t in host for t in tokens)


def _is_official_candidate(url: str, company: str) -> bool:
    low = (url or "").lower()
    if any(d in low for d in SKIP_DOMAINS) or _is_directory(low) or _is_government(low):
        return False
    host = urllib.parse.urlparse(low).netloc.replace("www.", "")
    return _is_same_brand_domain(host, company)


def _is_sales_email(value: str, context: str = "") -> bool:
    local = (value or "").split("@", 1)[0].lower().strip()
    if local in BLOCKED_EMAIL_LOCALS:
        return False
    if any(tok in local for tok in BLOCKED_EMAIL_SUBSTR):
        return False
    ctx = (context or "").lower()
    # If the page labels this contact as grievance/nodal/legal/careers, don't use as sales.
    blocked_ctx = ("grievance", "nodal officer", "nodal", "complaint", "legal", "compliance officer", "career", "recruit", "no-reply", "noreply")
    if any(tok in ctx for tok in blocked_ctx):
        return False
    return True


def _source_related_to_company(source_page: str, company: str) -> bool:
    host = urllib.parse.urlparse((source_page or "").lower()).netloc.replace("www.", "")
    if not host:
        return False
    if _is_directory(source_page):
        return True  # directory may mention company; contacts still marked unverified
    return _is_same_brand_domain(host, company)


def _email_belongs_to_company(email: str, company: str, source_page: str, origin: str) -> bool:
    domain = (email or "").rsplit("@", 1)[-1].lower().strip()
    if not domain or any(bad in domain for bad in BAD_EMAIL_DOMAINS):
        return False
    source_host = urllib.parse.urlparse(source_page).netloc.lower().replace("www.", "")
    source_root = source_host.split(":")[0]
    # Never attribute another organisation's email to this company.
    same_as_source = domain == source_root or source_root.endswith("." + domain) or domain.endswith("." + source_root)
    same_brand = _is_same_brand_domain(domain, company)
    if origin == "official":
        # Official page: accept email if its domain matches the company brand or the official site domain.
        return same_brand or same_as_source
    # Third-party/directory page: only accept emails whose domain clearly matches the company,
    # and only when the source itself is about that company (not a separate brand).
    return same_brand and _source_related_to_company(source_page, company)


def _format_indian_landline(digits: str) -> str:
    """Format Indian landline (digits starting with 0)."""
    d = re.sub(r"\D", "", digits or "")
    if not d.startswith("0"):
        d = "0" + d
    # 2-digit STD codes (011 Delhi, 022 Mumbai, 033 Kolkata, 044 Chennai, 020/040/079/080 sometimes)
    if len(d) == 11 and d[:3] in ("011", "022", "033", "044", "020", "040", "079", "080"):
        return f"{d[:3]}-{d[3:]}"
    # 3-digit STD codes (0522 Lucknow, 0141 Jaipur, 0120 Noida, etc.) => 0XXX-XXXXXXX
    if len(d) == 11:
        return f"{d[:4]}-{d[4:]}"
    # 2-digit STD with 8-digit local => 11? no, that's 10 digits total. handle 10/12.
    if len(d) == 10:
        # 0 + 2-digit STD + 7-digit local (e.g. 011xxxxxxx would be 10) - rare
        if d[:3] in ("011", "022", "033", "044", "020", "040", "079", "080"):
            return f"{d[:3]}-{d[3:]}"
        return f"{d[:4]}-{d[4:]}"
    if len(d) == 12:
        if d[:3] in ("011", "022", "033", "044"):
            return f"{d[:3]}-{d[3:]}"
        return f"{d[:5]}-{d[5:]}" if d.startswith("0") else d
    return d


def _clean_phone(raw: str, default_region: str = "IN") -> str:
    """Normalize published phone numbers. No guessing; invalid/ambiguous => empty.

    Display rules:
    - Indian mobiles: +91 XXXXXXXXXX
    - Indian landlines: 0STD-local (e.g. 0522-4030444, 011-26444812, 0141-6767000)
    - Toll-free 1800: 1800-XXX-XXXX (no +91)
    """
    s = (raw or "").strip()
    s = re.sub(r"(?i)^tel:", "", s).strip()
    s = s.split("?", 1)[0].split(",", 1)[0]
    s = _deobfuscate(s)
    # reject obvious non-phone junk (dates/prices/IDs) when raw is too structured
    if re.search(r"\b(?:19|20)\d{2}[-/]\d{1,2}[-/]\d{1,2}\b", s):
        return ""
    if re.search(r"[₹$€]\s*\d", s):
        return ""
    raw_compact = re.sub(r"[\s\-\(\)\.]", "", s)
    # reject long numeric IDs (GSTIN-like, account-like, >15 digits)
    digits_only = re.sub(r"\D", "", raw_compact)
    if len(digits_only) > 15:
        return ""
    s_norm = re.sub(r"[^\d+]", " ", s).strip()
    if not s_norm:
        return ""
    # Keep leading + only.
    if s_norm.count("+") > 1:
        s_norm = "+" + s_norm.replace("+", "")
    if "+" in s_norm and not s_norm.startswith("+"):
        s_norm = s_norm[s_norm.find("+"):]
    digits = re.sub(r"\D", "", s_norm)

    # Toll-free India (never +91)
    if digits.startswith("91") and len(digits) > 4 and digits[2:].startswith(("1800", "1860", "1850", "144")):
        digits = digits[2:]
    if digits.startswith(("1800", "1860", "1850")) and len(digits) == 11:
        return digits[:4] + "-" + digits[4:7] + "-" + digits[7:]
    if digits.startswith(("1800", "1860", "1850")) and len(digits) == 10:
        # sometimes written as 1800xxxxxx
        return digits[:4] + "-" + digits[4:7] + "-" + digits[7:]
    if digits.startswith("144") and len(digits) == 10:
        return digits[:3] + "-" + digits[3:6] + "-" + digits[6:]

    # Indian numbers
    if digits.startswith("91") and len(digits) == 12:
        n = digits[2:]
        if len(n) == 10 and n[0] in "6789":
            return "+91 " + n
        if len(n) == 10 and n[0] in "12345":
            # Indian landline given as +91-141... / +91-522... -> format as STD-local
            return _format_indian_landline("0" + n)
        if len(n) == 10 and n[0] == "0":
            return _format_indian_landline(n)
        return "+91 " + n
    if digits.startswith("91") and len(digits) == 13 and digits[2] == "0":
        # +91 0522... -> landline
        n = digits[3:]
        if len(n) == 10:
            return _format_indian_landline("0" + n)
        return "+91 " + digits[2:]
    if digits.startswith("91") and len(digits) > 12:
        # Could be +91 + STD landline without trunk 0
        n = digits[2:]
        if len(n) == 10 and n[0] in "6789":
            return "+91 " + n
        if len(n) in (10, 11) and n[0] in "1234567":
            return _format_indian_landline("0" + n)

    if len(digits) == 10 and digits[0] in "6789":
        return "+91 " + digits
    if digits.startswith("0") and 10 <= len(digits) <= 12:
        return _format_indian_landline(digits)
    if len(digits) == 11 and digits.startswith("1800"):
        return "1800-" + digits[4:7] + "-" + digits[7:]

    # International numbers with explicit +
    if s_norm.startswith("+") and 10 <= len(digits) <= 15:
        if digits.startswith("1") and len(digits) == 11:
            rest = digits[1:]
            # Reject obvious bad US misparse of Indian STD/mobile numbers.
            if rest.startswith(("522", "141", "1462", "11", "22", "33", "44", "20", "40", "79", "80", "120")):
                return ""
            if rest[0] in "6789":
                # likely Indian mobile misread as +1
                return ""
            return "+1 " + rest
        return "+" + digits

    # Bare 10-digit landline-like (no 0, no +91) - ambiguous; only accept if it looks like STD+number
    if default_region.upper() == "IN" and len(digits) == 10 and digits[0] in "2345":
        return _format_indian_landline("0" + digits)

    return ""


def _looks_like_phone(value: str) -> bool:
    digits = re.sub(r"\D", "", value or "")
    if not (8 <= len(digits) <= 15):
        return False
    # obvious placeholders
    if len(set(digits)) <= 2:
        return False
    if digits in {"1234567890", "0123456789", "9999999999", "0000000000"}:
        return False
    if digits.startswith("999999") or digits.startswith("000000"):
        return False
    return True

def extract_contacts(page_html: str, source_page: str, origin: str = "official", company: str = "") -> list[dict]:
    """Return sourced contact records found on a page.

    Each record: {type, value, label, source_page, origin, verified, sales_ok}.
    """
    # Never take contacts from an unrelated public page/brand.
    if origin != "official" and company and not _source_related_to_company(source_page, company):
        return []
    text = visible_text(page_html)
    deob = _deobfuscate(page_html)
    found: list[dict] = []
    seen: set[tuple[str, str, str]] = set()

    def add(kind: str, value: str, label: str, sales_ok: bool = True):
        key = (kind, value.lower() if kind == "email" else re.sub(r"\D", "", value), source_page)
        if not value or key in seen:
            return
        seen.add(key)
        found.append({
            "type": kind,
            "value": value,
            "label": label,
            "source_page": source_page,
            "origin": origin,
            "verified": origin == "official",
            "sales_ok": sales_ok,
        })

    # mailto: links
    for m in MAILTO_HREF_RE.finditer(deob):
        raw = _deobfuscate(m.group(1)).split("?")[0].strip().lower()
        if not raw or "@" not in raw:
            continue
        local, dom = raw.rsplit("@", 1)
        if not local or any(bad in dom for bad in BAD_EMAIL_DOMAINS):
            continue
        if not _email_belongs_to_company(raw, company, source_page, origin):
            continue
        # location unknown from href alone; use page-level context around match
        idx = text.lower().find(raw.lower())
        if idx >= 0:
            current, prev = _context_lines(text, idx)
            label = classify_location_context(current, prev)
        else:
            label = classify_location(text[:500])
        add("email", raw, label, sales_ok=_is_sales_email(raw, text[max(0, idx-60):idx+120] if idx >= 0 else ''))

    # visible/decoded emails
    for match in EMAIL_RE.finditer(text):
        value = match.group(0).lower()
        dom = value.rsplit("@", 1)[-1]
        if any(bad in dom for bad in BAD_EMAIL_DOMAINS):
            continue
        if not _email_belongs_to_company(value, company, source_page, origin):
            continue
        current, prev = _context_lines(text, match.start())
        add("email", value, classify_location_context(current, prev), sales_ok=_is_sales_email(value, current + " " + prev))

    # fallback: deobfuscated HTML with scripts/styles removed (catches meta/attribute emails)
    deob_clean = re.sub(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", deob, flags=re.S | re.I)
    for match in EMAIL_RE.finditer(deob_clean):
        value = match.group(0).lower()
        dom = value.rsplit("@", 1)[-1]
        if any(bad in dom for bad in BAD_EMAIL_DOMAINS):
            continue
        if not _email_belongs_to_company(value, company, source_page, origin):
            continue
        # no precise visible context; use page-level label
        add("email", value, classify_location(text[:800]), sales_ok=_is_sales_email(value, ""))

    # tel: links
    for m in TEL_HREF_RE.finditer(page_html):
        cleaned = _clean_phone(m.group(1), default_region="IN")
        if not cleaned or not _looks_like_phone(cleaned):
            continue
        # try to locate same number in visible text for context
        digits = re.sub(r"\D", "", cleaned)[-10:]
        idx = -1
        if digits:
            idx = re.sub(r"\D", " ", text).find(digits[:6])  # rough
        # better: search by last digits
        pos = -1
        plain_digits = re.sub(r"\D", "", text)
        if digits and digits in plain_digits:
            # approximate position by counting chars
            count = 0
            target = plain_digits.find(digits)
            for i, ch in enumerate(text):
                if ch.isdigit():
                    if count == target:
                        pos = i
                        break
                    count += 1
        if pos >= 0:
            current, prev = _context_lines(text, pos)
            label = classify_location_context(current, prev)
        else:
            label = classify_location(text[:500])
        add("phone", cleaned, label, sales_ok=True)

    # visible phone numbers
    for match in PHONE_RE.finditer(text):
        cleaned = _clean_phone(match.group(0), default_region="IN")
        if not cleaned or not _looks_like_phone(cleaned):
            continue
        current, prev = _context_lines(text, match.start())
        add("phone", cleaned, classify_location_context(current, prev), sales_ok=True)

    # JSON-LD telephone/email
    for sm in JSONLD_SCRIPT_RE.finditer(page_html):
        block = sm.group(1)
        if not block:
            continue
        try:
            data = json.loads(block.strip())
        except Exception:
            # fall back to regex inside JSON-LD
            data = None
        candidates = []
        if isinstance(data, dict):
            candidates = [data]
        elif isinstance(data, list):
            candidates = [x for x in data if isinstance(x, dict)]
        for obj in candidates:
            for key in ("telephone", "phone", "contactPoint"):
                val = obj.get(key)
                items = val if isinstance(val, list) else [val]
                for item in items:
                    if isinstance(item, dict):
                        item = item.get("telephone") or item.get("email")
                    if not isinstance(item, str):
                        continue
                    if "@" in item:
                        email = _deobfuscate(item).strip().lower()
                        if EMAIL_RE.fullmatch(email) and not any(bad in email for bad in BAD_EMAIL_DOMAINS):
                            if _email_belongs_to_company(email, company, source_page, origin):
                                add("email", email, classify_location(text[:500]), sales_ok=_is_sales_email(email, ""))
                    else:
                        cleaned = _clean_phone(item, default_region="IN")
                        if cleaned and _looks_like_phone(cleaned):
                            add("phone", cleaned, classify_location(text[:500]), sales_ok=True)
            email_val = obj.get("email")
            if isinstance(email_val, str):
                email = _deobfuscate(email_val).strip().lower()
                if EMAIL_RE.fullmatch(email) and not any(bad in email for bad in BAD_EMAIL_DOMAINS):
                    if _email_belongs_to_company(email, company, source_page, origin):
                        add("email", email, classify_location(text[:500]), sales_ok=_is_sales_email(email, ""))
        # regex fallback inside JSON-LD block
        if data is None:
            for em in EMAIL_RE.finditer(_deobfuscate(block)):
                email = em.group(0).lower()
                dom = email.rsplit("@", 1)[-1]
                if any(bad in dom for bad in BAD_EMAIL_DOMAINS):
                    continue
                if not _email_belongs_to_company(email, company, source_page, origin):
                    continue
                add("email", email, classify_location(text[:500]), sales_ok=_is_sales_email(email, ""))

    return found

def extract_address(page_html: str, source_page: str) -> dict | str:
    text = visible_text(page_html)
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.split("\n")]
    for i, line in enumerate(lines):
        low = line.lower()
        if not (10 <= len(line) <= 240):
            continue
        if any(bad in low for bad in ADDRESS_EXCLUDE):
            continue
        if any(h in low for h in LUCKNOW_HINTS) and any(h in low for h in ADDRESS_HINTS):
            value = line
            if line.endswith(",") and i + 1 < len(lines):
                nxt = lines[i + 1]
                if len(nxt) <= 80 and any(h in nxt.lower() for h in LUCKNOW_HINTS):
                    value = line + " " + nxt
            return {"value": value, "label": "Lucknow", "source_page": source_page}
    return "not found"


def extract_decision_maker(page_html: str, source_page: str, company: str) -> dict | str:
    """Only real published person names + roles; direct profile link if published."""
    text = visible_text(page_html)
    profile_links = LINKEDIN_PERSON_RE.findall(page_html)
    role_pattern = "(?:" + "|".join(re.escape(r) for r in ROLE_HINTS) + ")"
    name_pattern = r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z'.]+){1,2})\b"
    for line in text.split("\n"):
        line = re.sub(r"\s+", " ", line).strip()
        if not (10 <= len(line) <= 200):
            continue
        low = line.lower()
        if not any(r in low for r in ROLE_HINTS):
            continue
        if any(h in low for h in ("privacy", "cookie", "terms", "copyright", "all rights")):
            continue
        for name_match in re.finditer(name_pattern, line):
            name = name_match.group(1)
            parts = [p.lower().strip("'.") for p in name.split()]
            if any(p in NAME_STOP_WORDS for p in parts):
                continue
            if name.lower() == company.lower():
                continue
            explicit = re.search(
                re.escape(name) + r"\s*(?:[,|–—-]|\s-\s|\s+—\s+)\s*[^,|–—-]{0,40}" + role_pattern, line
            )
            role_match = re.search(role_pattern, low)
            profile = "not found"
            for link in profile_links:
                slug = link.rstrip("/").split("/in/")[-1].lower()
                if any(part in slug for part in parts):
                    profile = link
                    break
            if not (explicit or profile != "not found"):
                continue
            role = role_match.group(0) if role_match else "not found"
            return {
                "name": name, "role": role, "profile_url": profile,
                "label": classify_location(line), "source_page": source_page,
            }
    return "not found"


def _fetch(session: requests.Session, url: str) -> tuple[str, str]:
    try:
        resp = session.get(url, headers=HEADERS, timeout=7, allow_redirects=True)
        if resp.status_code == 200 and "text/html" in resp.headers.get("Content-Type", "text/html").lower():
            return resp.text, resp.url
        return "", f"HTTP {resp.status_code}"
    except Exception as exc:
        return "", str(exc)[:120]


def _search(query: str, max_results: int = 6, retries: int = 1) -> tuple[list[dict], str]:
    """Free DDGS search with backend fallback; returns (hits, error)."""
    errors = []
    for attempt in range(retries):
        for backend in ("api", "lite"):
            try:
                with DDGS(timeout=8) as ddgs:
                    hits = [
                        h for h in ddgs.text(query, region="in-en", backend=backend, max_results=max_results)
                        if str(h.get("href", "")).startswith("http")
                    ]
                if hits:
                    return hits, ""
                errors.append(f"{backend}: no results returned")
            except Exception as exc:
                errors.append(f"{backend}: {' '.join(str(exc).split())[:90]}")
            time.sleep(0.5 + attempt)
    return [], "; ".join(errors[:3])


def _discover_pages(session: requests.Session, company: str, item_url: str) -> tuple[list[tuple[str, str, str]], list[dict], str, list[str]]:
    """Return [(url, html, origin)], public search hits, status, fetch notes."""
    pages: list[tuple[str, str, str]] = []
    fetched: set[str] = set()
    all_hits: list[dict] = []
    errors: list[str] = []
    fetch_notes: list[str] = []

    queries = [
        f'"{company}" "Lucknow" official website contact',
        f'"{company}" "Lucknow" phone email address',
    ]
    ok_queries = 0
    for q in queries:
        hits, err = _search(q)
        if err:
            errors.append(f"{q[:60]}: {err}")
        else:
            ok_queries += 1
        for h in hits:
            if h.get("href") and h.get("href") not in {x.get("href") for x in all_hits}:
                all_hits.append(h)
        time.sleep(0.4)

    candidates = []
    if item_url and not any(d in item_url.lower() for d in SKIP_DOMAINS) and not _is_government(item_url):
        candidates.append(item_url)
    for h in all_hits:
        href = h.get("href", "")
        if href.startswith("http") and _is_official_candidate(href, company):
            root = urllib.parse.urlparse(href)
            origin_url = f"{root.scheme}://{root.netloc}/"
            if origin_url not in candidates:
                candidates.append(origin_url)

    for url in candidates[:4]:
        page_html, final_url = _fetch(session, url)
        if not page_html:
            short_err = final_url.split("(")[0].strip()[:60]
            fetch_notes.append(f"Official page {url} could not be read ({short_err}); using only sourced public pages if any.")
            continue
        if final_url in fetched:
            continue
        fetched.add(final_url)
        pages.append((final_url, page_html, "official"))
        root = urllib.parse.urlparse(final_url)
        host = root.netloc
        links = re.findall(r"""href=["']([^"']+)["']""", page_html, re.I)
        subpages = []
        for href in links:
            if href.startswith(("mailto:", "tel:", "javascript:", "#")):
                continue
            full = urllib.parse.urljoin(final_url, href).split("#")[0]
            parsed = urllib.parse.urlparse(full)
            if parsed.netloc != host or full in fetched:
                continue
            if any(hint in (parsed.path + " " + href).lower() for hint in CONTACT_PATH_HINTS):
                if full not in subpages:
                    subpages.append(full)
        for sub in subpages[:4]:
            sub_html, sub_final = _fetch(session, sub)
            if sub_html and sub_final not in fetched:
                fetched.add(sub_final)
                pages.append((sub_final, sub_html, "official"))

    # Free public sources (directories, press releases) as secondary evidence.
    first_token = company_tokens(company)[:1]
    first = first_token[0] if first_token else company.lower().split()[0]
    public_hits = [
        h for h in all_hits
        if h.get("href", "").startswith("http")
        and not h.get("href", "").lower().split("?")[0].endswith(".pdf")
        and not any(d in h.get("href", "").lower() for d in SKIP_DOMAINS)
        and not _is_government(h["href"])
        and not _is_official_candidate(h["href"], company)
        and first in (h.get("title", "") + " " + h.get("body", "")).lower()
    ]
    public_hits.sort(
        key=lambda h: (
            -sum(1 for k in ("contact", "phone", "email", "address") if k in (h.get("title", "") + " " + h.get("body", "")).lower()),
            0 if _is_directory(h["href"]) else 1,
        )
    )
    seen_hosts = {urllib.parse.urlparse(p[0]).netloc for p in pages}
    for h in public_hits[:6]:
        url = h["href"]
        host = urllib.parse.urlparse(url).netloc
        if any(url == p[0] for p in pages) or url in fetched or host in seen_hosts:
            continue
        pub_html, final_url = _fetch(session, url)
        if pub_html and first in visible_text(pub_html).lower():
            fetched.add(final_url)
            seen_hosts.add(urllib.parse.urlparse(final_url).netloc)
            pages.append((final_url, pub_html, "public"))

    if ok_queries == len(queries):
        status = "ok"
    elif ok_queries > 0:
        status = "partial: " + " | ".join(errors[:2])
    else:
        status = "blocked: " + " | ".join(errors[:2])
    return pages, all_hits, status, fetch_notes

def _pick_contact(records: list[dict], kind: str) -> dict | str:
    group = [r for r in records if r["type"] == kind and r.get("sales_ok", True)]
    if not group:
        group = [r for r in records if r["type"] == kind]  # fallback only if nothing sales-safe
    if not group:
        return "not found"
    group.sort(key=lambda r: (
        ORIGIN_RANK.get(r.get("origin", "public"), 9),
        LABEL_RANK.get(r["label"], 3),
        0 if r.get("sales_ok", True) else 1,
    ))
    return group[0]


def _all_contacts(records: list[dict], kind: str) -> list[dict]:
    out = []
    seen = set()
    for r in records:
        if r.get("type") != kind or not r.get("sales_ok", True):
            continue
        key = (r.get("value", "").lower(), r.get("source_page", ""))
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    out.sort(key=lambda r: (
        ORIGIN_RANK.get(r.get("origin", "public"), 9),
        LABEL_RANK.get(r.get("label"), 3),
        r.get("value", ""),
    ))
    return out


def _contact_form(pages: list[tuple[str, str, str]]) -> str:
    for url, page_html, _origin in pages:
        path = urllib.parse.urlparse(url).path.lower()
        if any(h in path for h in ("contact", "reach-us", "enquiry", "inquiry")) and "<form" in page_html.lower():
            return url
    return "not found"


URL_IN_TEXT_RE = re.compile(r"(?:https?://)?(?:www\.)?[a-zA-Z0-9.-]+\.(?:com|in|co\.in|org|net)/?[^\s,<>\"]*", re.I)


def _published_website(pages: list[tuple[str, str, str]], company: str) -> str:
    """Fallback: a company website actually printed on a fetched public page."""
    tokens = company_tokens(company)
    for url, page_html, origin in pages:
        if origin != "public":
            continue
        for match in URL_IN_TEXT_RE.finditer(visible_text(page_html)):
            candidate = match.group(0).rstrip(".,;)")
            low = candidate.lower()
            if not any(t in low for t in tokens):
                continue
            if any(d in low for d in DIRECTORY_DOMAINS + SKIP_DOMAINS + GOV_DOMAINS):
                continue
            if not low.startswith("http"):
                candidate = "https://" + candidate
            return f"{candidate} (page: {url})"
    return "not found"


def research_lead(item: Item, company_name: str = "", score: int | None = None) -> dict:
    """Stage A: sourced contact research for one real lead. Never invents data."""
    target = (company_name or "").strip()
    if not target or target.lower() in ("unknown", "none"):
        target = (item.title or "").split("|")[0].split("-")[0].strip()
    company = target or "Lucknow Business"

    result: dict[str, Any] = {
        "company": company,
        "score": score,
        "signal": getattr(item, "title", "") or "not found",
        "platform": infer_platform(getattr(item, "source", "") or getattr(item, "url", "")),
        "source_url": getattr(item, "url", "") or "not found",
        "website": "not found",
        "contact_form": "not found",
        "address": "not found",
        "decision_maker": "not found",
        "phone": "not found",
        "email": "not found",
        "phones": [],
        "emails": [],
        "next_steps": [],
        "search_status": "ok",
        "contact_name": "not found",
        "contact_role": "not found",
        "linkedin_url": "not found",
    }
    if not company:
        return result

    session = requests.Session()
    session.headers.update(HEADERS)
    pages, hits, search_status, fetch_notes = _discover_pages(session, company, result["source_url"])
    result["search_status"] = search_status
    result["fetch_notes"] = fetch_notes

    if search_status.startswith("blocked"):
        enqueue_retry(company, search_status, result["source_url"], QUEUE_PATH)
        result["next_steps"].append("Free search is blocked right now; queued for retry later.")
    elif search_status.startswith("partial"):
        result["next_steps"].append("Some free-search queries were blocked; results come from the queries and pages that loaded.")

    contacts: list[dict] = []
    for url, page_html, origin in pages:
        contacts.extend(extract_contacts(page_html, url, origin=origin, company=company))
        if result["website"] == "not found" and origin == "official":
            parsed = urllib.parse.urlparse(url)
            result["website"] = f"{parsed.scheme}://{parsed.netloc}/"
        if result["address"] == "not found":
            addr = extract_address(page_html, url)
            if addr != "not found":
                result["address"] = addr
        if result["decision_maker"] == "not found":
            dm = extract_decision_maker(page_html, url, company)
            if dm != "not found":
                result["decision_maker"] = dm

    # Targeted second pass only when a phone or email is still missing.
    if not any(c["type"] == "phone" and c.get("sales_ok", True) for c in contacts) or not any(c["type"] == "email" and c.get("sales_ok", True) for c in contacts):
        extra_hits, extra_err = _search(f'"{company}" "Lucknow" contact phone email')
        if extra_err:
            fetch_notes.append("Targeted contact search was blocked: " + extra_err[:100])
        seen_hosts = {urllib.parse.urlparse(p[0]).netloc for p in pages}
        extra_pages = []
        first = (company_tokens(company)[:1] or [company.lower().split()[0]])[0]
        for h in extra_hits[:5]:
            url = h.get("href", "")
            host = urllib.parse.urlparse(url).netloc
            if not url.startswith("http") or url.lower().split("?")[0].endswith(".pdf"):
                continue
            if any(d in url.lower() for d in SKIP_DOMAINS) or _is_government(url) or _is_official_candidate(url, company):
                continue
            if host in seen_hosts or first not in (h.get("title", "") + " " + h.get("body", "")).lower():
                continue
            pub_html, final_url = _fetch(session, url)
            if pub_html and first in visible_text(pub_html).lower():
                seen_hosts.add(urllib.parse.urlparse(final_url).netloc)
                extra_pages.append((final_url, pub_html, "public"))
            if len(extra_pages) >= 2:
                break
        for url, page_html, origin in extra_pages:
            contacts.extend(extract_contacts(page_html, url, origin=origin, company=company))
            if result["address"] == "not found":
                addr = extract_address(page_html, url)
                if addr != "not found":
                    result["address"] = addr
            if result["decision_maker"] == "not found":
                dm = extract_decision_maker(page_html, url, company)
                if dm != "not found":
                    result["decision_maker"] = dm
        pages.extend(extra_pages)

    result["contact_form"] = _contact_form(pages)
    if result["website"] == "not found":
        result["website"] = _published_website(pages, company)

    result["phones"] = _all_contacts(contacts, "phone")
    result["emails"] = _all_contacts(contacts, "email")
    result["phone"] = _pick_contact(contacts, "phone")
    result["email"] = _pick_contact(contacts, "email")

    if isinstance(result["decision_maker"], dict):
        dm = result["decision_maker"]
        result["contact_name"] = dm["name"]
        result["contact_role"] = dm["role"]
        result["linkedin_url"] = dm["profile_url"]
    if isinstance(result["phone"], dict):
        result["phone_plain"] = result["phone"]["value"]
    if isinstance(result["email"], dict):
        result["email_plain"] = result["email"]["value"]

    if result["phone"] == "not found":
        result["next_steps"].append("Phone: not found — check the company's official contact page or a public Lucknow business directory.")
    if result["email"] == "not found":
        result["next_steps"].append("Email: not found — check the official website's contact form or published branch email.")
    if result["decision_maker"] == "not found":
        result["next_steps"].append("Decision-maker: not found — check the company's published team/leadership page or LinkedIn company People tab.")
    if result["address"] == "not found":
        result["next_steps"].append("Lucknow address: not found — verify from the official contact page or a public listing.")
    return result


def infer_platform(source: str) -> str:
    low = (source or "").lower()
    if "linkedin" in low:
        return "LinkedIn"
    if "instagram" in low:
        return "Instagram"
    if "facebook" in low:
        return "Facebook"
    if "rss" in low or "news" in low or "google" in low:
        return "News"
    return "Website"
