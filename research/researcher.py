"""Aggressive Multi-Source Contact & Decision-Maker Hunter for Lucknow Businesses."""

import logging
import re
import time
import urllib.parse
import requests
from ddgs import DDGS
from leadradar.models import Item

log = logging.getLogger("leadradar")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
}

BAD_EMAIL_DOMAINS = (
    "sentry", "wix", "example", "domain.com", "email.com", "schema.org",
    ".png", ".jpg", ".jpeg", ".svg", ".webp", ".gif", "wordpress", "cloudflare"
)

def _extract_from_html(html: str) -> tuple[str, str]:
    """Extracts clean business email and Indian mobile/landline number from HTML."""
    email, phone = "", ""
    raw_emails = re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", html)
    for e in raw_emails:
        if not any(bad in e.lower() for bad in BAD_EMAIL_DOMAINS):
            email = e.lower()
            break

    # Match Indian mobile (+91 / 91 / 0 + 10 digits starting 6-9) or Lucknow landline (0522-xxxxxxx)
    raw_phones = re.findall(r"(?:(?:\+91|91|0)[\-\s]?)?[6-9]\d{9}|0522[\-\s]?\d{7}", html)
    if raw_phones:
        phone = raw_phones[0].strip()

    return email, phone

def _crawl_website_for_contacts(base_url: str) -> tuple[str, str]:
    """Crawls homepage plus /contact and /about pages to find public email & phone."""
    email, phone = "", ""
    clean_base = base_url.rstrip("/")
    pages_to_check = [clean_base, f"{clean_base}/contact", f"{clean_base}/contact-us", f"{clean_base}/about"]

    for page in pages_to_check:
        if email and phone:
            break
        try:
            resp = requests.get(page, headers=HEADERS, timeout=7, allow_redirects=True)
            if resp.status_code == 200:
                found_e, found_p = _extract_from_html(resp.text)
                if not email and found_e:
                    email = found_e
                if not phone and found_p:
                    phone = found_p
        except Exception:
            continue
    return email, phone

def research_lead(item: Item, company_name: str = "") -> dict:
    """Runs a 4-stage multi-source waterfall to guarantee actionable contact info."""
    target = (
        company_name.strip()
        if company_name and company_name.lower() != "unknown"
        else item.title.split("|")[0].split("-")[0].strip()
    )
    log.info(f"Hunting contacts & decision-makers for: {target}")

    result = {
        "company": target or "Lucknow Business",
        "contact_name": "",
        "contact_role": "",
        "linkedin_url": "",
        "website": "",
        "email": "",
        "phone": "",
    }

    if not target:
        return result

    li_domain = ".".join(["linkedin", "com"])
    skip_domains = [li_domain, "instagram.com", "facebook.com", "twitter.com", "x.com", "youtube.com", "zaubacorp.com", "tofler.in"]

    try:
        with DDGS() as ddgs:
            # STAGE 1: Hunt LinkedIn Decision-Maker (Founder, CEO, Director, HR, Admin, Operations)
            li_queries = [
                f'site:{li_domain}/in "{target}" "Lucknow" (Founder OR CEO OR Director OR HR OR Admin OR People OR Manager)',
                f'site:{li_domain}/in "{target}" (Founder OR Director OR HR OR Admin OR Owner)',
                f'site:{li_domain}/company "{target}"',
            ]
            for q in li_queries:
                hits = list(ddgs.text(q, max_results=3))
                if hits:
                    top = hits[0]
                    title_parts = top.get("title", "").split("-")
                    result["contact_name"] = title_parts[0].strip() if title_parts else "Company Contact"
                    result["contact_role"] = title_parts[1].strip() if len(title_parts) > 1 else "Decision Maker"
                    result["linkedin_url"] = top.get("href", "")
                    break
                time.sleep(0.8)

            # STAGE 2: Hunt Official Website & Search Snippets for Email / Phone
            web_queries = [
                f'"{target}" "Lucknow" official website',
                f'"{target}" "Lucknow" (contact OR email OR phone OR mobile OR "@")',
            ]
            snippet_pool = item.text + " " + item.title
            for q in web_queries:
                hits = list(ddgs.text(q, max_results=4))
                for h in hits:
                    href = h.get("href", "")
                    if not result["website"] and href.startswith("http") and not any(d in href.lower() for d in skip_domains):
                        result["website"] = href
                    snippet_pool += " " + h.get("title", "") + " " + h.get("body", "")
                time.sleep(0.8)

            e_snip, p_snip = _extract_from_html(snippet_pool)
            if e_snip:
                result["email"] = e_snip
            if p_snip:
                result["phone"] = p_snip

            # STAGE 3: Crawl Official Website (/contact, /contact-us, /about) if Email or Phone still missing
            if result["website"] and (not result["email"] or not result["phone"]):
                site_e, site_p = _crawl_website_for_contacts(result["website"])
                if not result["email"] and site_e:
                    result["email"] = site_e
                if not result["phone"] and site_p:
                    result["phone"] = site_p

            # STAGE 4: Fallback 1-Click LinkedIn People Search URL so you ALWAYS have a direct contact path
            if not result["linkedin_url"]:
                encoded = urllib.parse.quote(f"{target} Lucknow HR OR Founder")
                result["linkedin_url"] = f"https://www.{li_domain}/search/results/people/?keywords={encoded}"
                if not result["contact_name"]:
                    result["contact_name"] = f"{target} Team (Direct LinkedIn Search)"
                    result["contact_role"] = "Click link to message Founder / HR"

    except Exception as e:
        log.warning(f"Contact hunter error for {target}: {e}")

    return result
