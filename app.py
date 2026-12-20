import os
import sys
from datetime import datetime
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

from navigator import (
    detect_blocker,
    extract_dealership_zip,
    find_new_inventory_url,
    find_and_open_vdp
)

from form_solver import submit_inquiry_and_verify


def normalize_url(url: str) -> str:
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    return url


def run(homepage_url: str) -> int:
    url = normalize_url(homepage_url)
    domain = urlparse(url).netloc.replace("www.", "")
    os.makedirs("screenshots", exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    print(f"[*] Target Dealership: {url}")

    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome",
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )
        context = browser.new_context(
            viewport={"width": 1366, "height": 768},
            locale="en-US",
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
        )
        context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        page = context.new_page()

        print("[1/4] Opening homepage...")
        try:
            resp = page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(2500)
        except Exception as e:
            print(f"[FAILED] Coult not load homepage: {e}")
            browser.close()
            return 1

        blocker = detect_blocker(page, resp.status if resp else None)
        if blocker:
            shot = f"screenshots/{domain}_{ts}_blocked.png"
            page.screenshot(path=shot)
            print(f"[BLOCKED] {blocker} (Screenshot: {shot})")
            browser.close()
            return 2

        dealership_zip = extract_dealership_zip(page) or "60601"
        print(f"    Detected Dealership ZIP: {dealership_zip}")


        print("[2/4] Searching for New Vehicle Inventory page...")
        inv_url = find_new_inventory_url(page, url)
        if not inv_url:
            shot = f"screenshots/{domain}_{ts}_no_inv.png"
            page.screenshot(path=shot)
            print(f"[FAILED] Could not locate New Inventory link (Screenshot: {shot})")
            browser.close()
            return 1

        print(f"    Found Inventory URL: {inv_url}")
        resp = page.goto(inv_url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3000)

        blocker = detect_blocker(page, resp.status if resp else None)
        if blocker:
            shot = f"screenshots/{domain}_{ts}_inv_blocked.png"
            page.screenshot(path=shot)
            print(f"[BLOCKED] On inventory page: {blocker} (Screenshot: {shot})")
            browser.close()
            return 2


        print("[3/4] Selecting a vehicle and opening VDP...")
        vdp_url = find_and_open_vdp(page)
        if not vdp_url:
            shot = f"screenshots/{domain}_{ts}_no_vdp.png"
            page.screenshot(path=shot)
            print(f"[FAILED] Could not open any Vehicle Details Page (Screenshot: {shot})")
            browser.close()
            return 1

        print(f"    Opened VDP: {vdp_url}")

        vdp_zip = extract_dealership_zip(page)
        if vdp_zip:
            dealership_zip = vdp_zip


        print("[4/4] Submitting test lead inquiry...")
        confirmed, detail = submit_inquiry_and_verify(page, dealership_zip)
        status_tag = "CONFIRMED" if confirmed else "FAILED"
        shot = f"screenshots/{domain}_{ts}_{status_tag.lower()}.png"
        page.screenshot(path=shot)

        print(f"[{status_tag}] {detail}")
        print(f"    Proof screenshot saved: {shot}")
        browser.close()
        return 0 if confirmed else 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python app.py <dealership_homepage_url>")
        sys.exit(1)
    sys.exit(run(sys.argv[1]))
