"""
modules/brave_browser_cdp.py
â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
Attaches Playwright to an already-running Brave browser via Chrome
DevTools Protocol (CDP).

REQUIREMENT: Brave must have been launched with:
    --remote-debugging-port=9222
Use `launch_brave_debug.bat` (in project root) for this.
"""

import logging
from playwright.sync_api import sync_playwright, BrowserContext, Page
from config import CDP_ENDPOINT

log = logging.getLogger(__name__)


def attach_to_brave() -> tuple:
    """
    Returns (playwright_instance, browser, context).
    Raises RuntimeError with a clear message if Brave is not running
    in debug mode.
    """
    p = sync_playwright().start()
    try:
        browser = p.chromium.connect_over_cdp(CDP_ENDPOINT)
        log.info(f"[OK] Attached to Brave via CDP at {CDP_ENDPOINT}")
    except Exception as e:
        p.stop()
        raise RuntimeError(
            f"\n{'='*60}\n"
            f"[ERROR] Could not connect to Brave at {CDP_ENDPOINT}\n"
            f"{'='*60}\n"
            f"ACTION REQUIRED:\n"
            f"  1. Close your current Brave browser.\n"
            f"  2. Double-click  launch_brave_debug.bat  in the project folder.\n"
            f"  3. Wait for Brave to open, then run  python automation_runner.py  again.\n"
            f"{'='*60}\n"
            f"Technical error: {e}"
        )

    context = browser.contexts[0]
    log.info(f"   Open tabs: {[p.url for p in context.pages]}")
    return p, browser, context


def get_or_create_page(context: BrowserContext) -> Page:
    """
    Returns a working page from the existing context.
    Reuses the first non-about:blank page, or creates a new one.
    """
    for page in context.pages:
        if page.url not in ("about:blank", "chrome://newtab/"):
            return page
    return context.new_page()


def open_fresh_page(context: BrowserContext) -> Page:
    """Opens a brand-new tab and returns it."""
    page = context.new_page()
    return page

