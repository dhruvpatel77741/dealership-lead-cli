# dealership-lead-cli

A Python and Playwright CLI tool that takes any dealership homepage URL, navigates to its new-vehicle inventory, opens a Vehicle Details Page (VDP), submits a test lead inquiry, and reports whether the site confirmed receipt. Zero LLM calls are used at runtime.

## Setup

```bash
python3 -m venv env
source env/bin/activate
pip install -r requirements.txt
playwright install chromium
```

## How to Run

```bash
python app.py <dealership_homepage_url>
```

Example:
```bash
python app.py [https://www.mcgrathlexusofchicago.com](https://www.mcgrathlexusofchicago.com)
```

Test lead details used by the tool:
- **First name:** Test
- **Last name:** Lead
- **Phone:** 847-654-3210
- **Email:** test@gmail.com
- **ZIP code:** Automatically detected from the dealership's homepage

Each run prints `[CONFIRMED]`, `[BLOCKED]`, or `[FAILED]` and saves a proof screenshot to `screenshots/`.

## Live Test Results

| Dealership | Result | Verification |
| --- | --- | --- |
| `https://www.mcnaughtcadillac.com` | **CONFIRMED** | DOM phrase (`'successfully submitted'`) on VDP modal |
| `https://www.burlingtonhyundai.ca` | **CONFIRMED** | DOM phrase (`'thank you'`) + Contact Form 7 `HTTP 200 POST` |
| `https://www.larryroeschvw.com` | **CONFIRMED** | DOM phrase (`'thank you'`) + `HTTP 200 POST -> /api/loglead/save` |
| `https://www.guelphhyundai.com` | **CONFIRMED** | DOM phrase (`'thank you'`) + `HTTP 202 POST -> https://p.api.orb.ee/leads/submit` |
| `https://www.mcgrathlexusofchicago.com` | **CONFIRMED** | DOM phrase (`'request has been sent'`) + `HTTP 200 POST -> https://api.dg.toyota.com/lead/v2?mstLeads=false` |
| `https://www.barriehonda.com` | **BLOCKED** | HTTP 403 Cloudflare security verification challenge |

All 6 proof screenshots are included in `screenshots/`.

## Blockers & Troubleshooting

1. **False-positive network confirmations (`foxvalleyvw.com`):**
   - *Blocker:* Background tracking requests triggered the network listener because the URL contained `"lead"` (`https://autoleadstar.com/api/users/me/...`).
   - *Fix:* Added ad/analytics/widget endpoints (including `autoleadstar.com/api/users`, Google Tag Manager, DoubleClick, Clarity, and Facebook) to `ignore_substrings`.
   - *Verification:* Cross-checked `[CONFIRMED]` runs against their saved screenshots to ensure a real thank-you/confirmation screen appeared.

2. **Overly broad validation error matching (`burlingtonhyundai.ca`, `larryroeschvw.com`):**
   - *Blocker:* Including the bare word `"captcha"` in `ERROR_PHRASES` caused real confirmation pages to be flagged as failed whenever sites displayed standard reCAPTCHA boilerplate text in the footer.
   - *Fix:* Replaced bare `"captcha"` with specific rejection phrases (`"error with the recaptcha"`, `"recaptcha failed"`).
   - *Verification:* Re-ran both sites and confirmed they reported `[CONFIRMED]` with matching thank-you screenshots and real `HTTP 200 POST` lead submissions.

3. **WAF / bot protection (`barriehonda.com`):**
   - *Blocker:* Sites behind Cloudflare Turnstile returned `HTTP 403` before reaching the inventory page.
   - *Handling:* Detected HTTP 403 challenges cleanly, saved the blocker screenshot, and reported `[BLOCKED]` honestly rather than retrying indefinitely.
