from __future__ import annotations
from datetime import datetime, timedelta
from playwright.sync_api import Page, Frame

TEST_LEAD = {
    "first_name": "Test",
    "last_name": "Lead",
    "phone": "847-654-3210",
    "email": "test@gmail.com"
}

TRIGGER_BUTTON_TEXTS = [
    "check availability",
    "get e-price",
    "get today's price",
    "request info",
    "request more info",
    "inquire now",
    "confirm availability",
    "get internet price",
    "contact us",
    "get a quote",
    "request a quote",
    "unlock instant quote",
    "discover the offer",
    "express test drive",
    "book a test drive",
    "get pricing"
]

CONFIRMATION_PHRASES = [
    "thank you",
    "thanks for",
    "we received your",
    "we have received your",
    "submission received",
    "request has been sent",
    "inquiry has been received",
    "representative will contact",
    "specialist will reach out",
    "shortly",
    "successfully submitted",
    "form has been submitted"
]

ERROR_PHRASES = [
    "the field is required",
    "please fill in the required",
    "one or more fields have an error",
    "validation failed",
    "is required.",
    "error with the recaptcha",
    "recaptcha failed",
]

ignore_substrings = (
    "cdn-cgi",
    "challenge-platform",
    "analytics",
    "telemetry",
    "doubleclick",
    "google-analytics",
    "google.com/",
    "googletagmanager.com",
    "googlesyndication.com",
    "clarity.ms",
    "facebook.com"
)


def _reveal_hidden_form(page: Page) -> None:
    """Clicks a primary CTA button if no lead form inputs are visible yet."""
    for label in TRIGGER_BUTTON_TEXTS:
        btn = page.locator(f"button:has-text('{label}'), a:has-text('{label}')").first
        try:
            if btn.is_visible(timeout=500):
                btn.click(timeout=3000)
                page.wait_for_timeout(2000)
                return
        except Exception:
            continue


def _classify_field(attrs: str) -> str | None:
    """Maps input metadata string to one of our lead fields."""
    a = attrs.lower()
    if any(k in a for k in ["first", "fname", "given"]):
        return "first_name"
    if any(k in a for k in ["last", "lname", "surname", "family"]):
        return "last_name"
    if any(k in a for k in ["full_name", "fullname", "your name", "name"]):
        return "full_name"
    if any(k in a for k in ["email", "e-mail"]):
        return "email"
    if any(k in a for k in ["phone", "tel", "mobile", "cell"]):
        return "phone"
    if any(k in a for k in ["zip", "postal"]):
        return "zip"
    if any(k in a for k in ["comment", "message", "question", "note"]):
        return "comment"
    return None


def _fill_in_context(ctx: Page | Frame, dealership_zip: str) -> int:
    """Fills visible text/email/phone/date inputs inside a Page or Frame. Returns count filled."""
    inputs = ctx.locator("input:visible, textarea:visible")
    count = inputs.count()
    filled = 0
    filled_keys = set()

    for i in range(count):
        el = inputs.nth(i)
        try:
            input_type = (el.get_attribute("type") or "text").lower()
            if input_type in ("hidden", "submit", "button", "checkbox", "radio", "file", "search"):
                continue

            if input_type == "date":
                tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
                el.fill(tomorrow, timeout=2000)
                filled += 1
                continue

            el_id = el.get_attribute("id") or ""
            label_text = ""
            if el_id:
                lbl = ctx.locator(f"label[for='{el_id}']").first
                if lbl.count() > 0:
                    label_text = lbl.inner_text()

            meta = " ".join([
                el.get_attribute("name") or "",
                el_id,
                el.get_attribute("placeholder") or "",
                el.get_attribute("aria-label") or "",
                input_type,
                label_text
            ])

            field_key = _classify_field(meta)
            if not field_key or field_key in filled_keys:
                continue

            if field_key == "zip":
                value = dealership_zip
            elif field_key == "full_name":
                value = f"{TEST_LEAD['first_name']} {TEST_LEAD['last_name']}"
            elif field_key == "comment":
                value = "Hello, I would like to confirm if this vehicle is currently available."
            else:
                value = TEST_LEAD[field_key]

            el.fill(value, timeout=2000)
            filled_keys.add(field_key)
            filled += 1
        except Exception:
            continue

    return filled


def submit_inquiry_and_verify(page: Page, dealership_zip: str) -> tuple[bool, str]:
    """Finds form (on page or iframe), fills it, submits, and checks confirmation."""
    network_confirmed = []

    def on_response(response):
        try:
            if response.request.method == "POST" and response.status in (200, 201, 202):
                url_low = response.url.lower()
                if any(noise in url_low for noise in ignore_substrings):
                    return
                if any(k in url_low for k in ["lead", "inquiry", "/form", "form-", "crm", "prospect", "submit", "contact"]):
                    network_confirmed.append(f"HTTP {response.status} POST -> {response.url[:80]}")
        except Exception:
            pass

    page.on("response", on_response)

    # Try filling directly first; if fewer than 3 fields found, click a CTA to open modal
    target_ctx: Page | Frame = page
    filled_count = _fill_in_context(page, dealership_zip)

    if filled_count < 3:
        _reveal_hidden_form(page)
        filled_count = _fill_in_context(page, dealership_zip)

    # Scroll down in case the lead form or CTA is below the fold
    if filled_count < 3:
        page.mouse.wheel(0, 1200)
        page.wait_for_timeout(1500)
        _reveal_hidden_form(page)
        filled_count = _fill_in_context(page, dealership_zip)

    # Check iframes if main page still doesn't have enough fields
    if filled_count < 3:
        for frame in page.frames:
            if frame == page.main_frame:
                continue
            f_count = _fill_in_context(frame, dealership_zip)
            if f_count >= 3:
                target_ctx = frame
                filled_count = f_count
                break

    if filled_count < 3:
        return False, f"Could not locate a complete lead form (only matched {filled_count} fields)"

    # Dismiss cookie banners (button, link, or role=button)
    for label in ["Accept all", "Accept All", "Accept", "Got it", "Ok"]:
        try:
            cookie_btn = page.get_by_role("button", name=label).first
            if cookie_btn.is_visible(timeout=300):
                cookie_btn.click(force=True, timeout=1500)
                page.wait_for_timeout(500)
                break
        except Exception:
            continue

    # Click submit button inside the active context
    submit_selectors = [
        "button[type='submit']:visible",
        "input[type='submit']:visible",
        "button:has-text('Submit'):visible",
        "button:has-text('Check Availability'):visible",
        "button:has-text('Confirm Availability'):visible",
        "button:has-text('Get E-Price'):visible",
        "button:has-text('Get Quote'):visible",
        "button:has-text('Request'):visible",
        "button:has-text('Send'):visible",
    ]

    submitted = False
    for sel in submit_selectors:
        btn = target_ctx.locator(sel).first
        try:
            if btn.is_visible(timeout=500):
                btn.scroll_into_view_if_needed(timeout=2000)
                network_confirmed.clear()
                btn.click(timeout=4000)
                submitted = True
                break
        except Exception:
            continue

    if not submitted:
        return False, "Filled form fields, but could not find/click a visible submit button"

    # Wait for network & DOM transition
    page.wait_for_timeout(9000)

    # Reject submission if visible validation or reCAPTCHA errors are present
    for ctx in [page] + list(page.frames):
        try:
            body_text = (ctx.inner_text("body") or "").lower()
            for err in ERROR_PHRASES:
                if err in body_text:
                    return False, f"Form submission blocked by validation error ('{err}')"
        except Exception:
            continue

    # Check DOM confirmation text across main page and frames
    for ctx in [page] + list(page.frames):
        try:
            body_text = (ctx.inner_text("body") or "").lower()
            for phrase in CONFIRMATION_PHRASES:
                if phrase in body_text:
                    net_note = f" | Network: {network_confirmed[0]}" if network_confirmed else ""
                    return True, f"CONFIRMED via DOM phrase ('{phrase}'){net_note}"
        except Exception:
            continue

    if network_confirmed:
        return True, f"CONFIRMED via network response ({network_confirmed[0]})"

    return False, "Form submitted, but no confirmation message or lead API 200 response detected"