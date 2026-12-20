from __future__ import annotations
import re
from urllib.parse import urljoin, urlparse
from playwright.sync_api import Page

NEW_INVENTORY_POSITIVE = [
    "new-vehicles",
    "new-inventory",
    "searchnew",
    "new_vehicles",
    "newcars",
    "inventory/new",
    "new-cars",
    "shop-new"
]

NEW_INVENTORY_NEGATIVE = [
    "used",
    "pre-owned",
    "preowned",
    "certified",
    "cpo",
    "special",
    "service",
    "parts",
    "finance",
    "about",
    "contact",
    "trade",
    "category",
    "uncategorized",
    "blog",
    "news",
    "tag",
]

VDP_URL_PATTERNS = [
    r"/inventory/new-",
    r"/vehicle-details/",
    r"/new/[^/]+/\d{4}-",
    r"/detail/",
    r"[A-HJ-NPR-Z0-9]{17}"  # 17-character VIN in URL
]

BLOCKER_SIGNATURES = [
    "access denied",
    "attention required! | cloudflare",
    "verify you are human",
    "just a moment...",
    "pardon our interruption",
    "incapsula incident",
    "enable javascript and cookies to continue"
]


def detect_blocker(page: Page, status_code: int | None) -> str | None:
    """Checks HTTP status and page content for common WAF/bot blocks."""
    if status_code in (403, 429, 503):
        return f"HTTP {status_code} response (likely WAF/bot block)"
    try:
        title = (page.title() or "").lower()
        body_snippet = (page.inner_text("body")[:1500] or "").lower()
        for sig in BLOCKER_SIGNATURES:
            if sig in title or sig in body_snippet:
                return f"Bot protection challenge detected ('{sig}')"
    except Exception:
        pass
    return None


def extract_dealership_zip(page: Page) -> str | None:
    """Extracts a 5-digit US ZIP code from the dealership's page text/footer."""
    try:
        footer_text = ""
        if page.locator("footer").count() > 0:
            footer_text = page.locator("footer").first.inner_text()
        matches = re.findall(r"\b[0-9]{5}(?:-[0-9]{4})?\b", footer_text)
        if matches:
            return matches[0][:5]

        body_text = page.inner_text("body")
        state_zip = re.findall(r"\b[A-Z]{2}\s+([0-9]{5})\b", body_text)
        if state_zip:
            return state_zip[0]
    except Exception:
        pass
    return None


def find_new_inventory_url(page: Page, base_url: str) -> str | None:
    """Scores all anchor tags on the homepage to locate the New Inventory page."""
    base_domain = urlparse(base_url).netloc.replace("www.", "")
    anchors = page.evaluate("""() => {
        return Array.from(document.querySelectorAll('a[href]')).map(a => ({
            href: a.href,
            text: (a.innerText || a.getAttribute('aria-label') || '').trim().toLowerCase()
        }));
    }""")

    best_url = None
    best_score = 0

    for a in anchors:
        href = a["href"]
        text = a["text"]
        parsed = urlparse(href)

        if parsed.scheme not in ("http", "https"):
            continue
        if base_domain not in parsed.netloc:
            continue

        path = parsed.path.lower()
        if path in ("", "/"):
            continue

        score = 0
        for kw in NEW_INVENTORY_POSITIVE:
            if kw in path:
                score += 10

        if "new" in text and ("inventory" in text or "vehicle" in text or "car" in text or "shop" in text):
            score += 8
        elif text == "new":
            score += 5

        for neg in NEW_INVENTORY_NEGATIVE:
            if neg in path or neg in text:
                score -= 12

        if score > best_score:
            best_score = score
            best_url = href

    return best_url if best_score > 0 else None


def find_and_open_vdp(page: Page) -> str | None:
    """Finds a vehicle details page link from the inventory listing and opens it."""
    base_domain = urlparse(page.url).netloc.replace("www.", "")

    page.mouse.wheel(0, 800)
    page.wait_for_timeout(2000)

    anchors = page.evaluate("""() => {
        return Array.from(document.querySelectorAll('a[href]')).map(a => ({
            href: a.href,
            text: (a.innerText || '').trim().toLowerCase()
        }));
    }""")

    candidates = []
    for a in anchors:
        href = a["href"]
        text = a["text"]
        parsed = urlparse(href)

        if parsed.scheme not in ("http", "https"):
            continue
        if base_domain not in parsed.netloc:
            continue

        path = parsed.path.lower()
        if any(skip in path for skip in ["/maps", "/directions", "/about", "/contact", "/service", "/finance"]):
            continue
        
        if any(re.search(pat, href, re.IGNORECASE) for pat in VDP_URL_PATTERNS):
            candidates.append(href)
        elif any(cta in text for cta in ["view details", "check availability", "get e-price", "more details"]):
            if href and not href.endswith('#'):
                candidates.append(href)

    seen = set()
    unique_candidates = [u for u in candidates if not (u in seen or seen.add(u))]

    for candidate_url in unique_candidates[:5]:
        try:
            resp = page.goto(candidate_url, wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(2500)
            if resp and resp.status < 400:
                return page.url
        except Exception:
            continue

    return None
        