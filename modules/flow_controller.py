"""
modules/flow_controller.py
──────────────────────────
All UI interaction with Google Flow (labs.google.fx/tools/flow).

Key behaviours implemented (per user spec / screenshots):

  Screenshot 5 — Home page:
    • Always click "+ New project" before starting each row.

  Screenshot 2 — Config panel:
    • Ensure Video / Frames / 16:9 / x1 / Veo 3.1 - Fast are active.
    • The config panel appears after a new project opens.

  Screenshot 3 — Frame upload overlay:
    • Click "Start" → overlay opens → click "Upload image" → file chooser.
    • Wait for the UI to show 100 % render before moving on.
    • Repeat for "End".

  User requirement:
    • After BOTH frames are 100 %, paste the prompt and press Enter.

  Screenshot 4 — Download:
    • After video is generated, click the 3-dot (⋮) menu on the video card.
    • Click "Download" → sub-menu opens.
    • Click "1080p" to download at upscaled 1080p resolution.
"""

import logging
import re
import time
import pyperclip
from pathlib import Path
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError

from config import (
    FLOW_HOME_URL,
    REQUIRED_CONFIG,
    FLOW_SELECTORS,
    POST_CLICK_DELAY,
    IMAGE_RENDER_TIMEOUT,
    GENERATION_TIMEOUT,
    POLL_INTERVAL,
    VIDEOS_DIR,
    VIDEO_NAME_TEMPLATE,
)

log = logging.getLogger(__name__)


# ── Helper: robust click ────────────────────────────────────────────────────


def _click(page: Page, locator, label: str = ""):
    """Click a locator and wait POST_CLICK_DELAY ms."""
    locator.click()
    page.wait_for_timeout(POST_CLICK_DELAY)
    if label:
        log.info(f"   Clicked: {label}")


_CONFIG_TAB_SELECTOR_BY_LABEL = {
    "Video": FLOW_SELECTORS["video_tab"],
    "Frames": FLOW_SELECTORS["frames_tab"],
    "16:9": FLOW_SELECTORS["landscape_tab"],
    "x1": FLOW_SELECTORS["count_x1_tab"],
}


# ── Phase A: Create new project ─────────────────────────────────────────────


def create_new_project(page: Page):
    """
    Navigate to Flow home (screenshot 5) and click '+ New project'.
    Always do this before processing each row for a clean slate.
    """
    log.info("Navigating to Google Flow home page...")
    page.goto(FLOW_HOME_URL, wait_until="domcontentloaded", timeout=30_000)
    page.wait_for_timeout(2_000)  # let the page settle

    # The button text is "New project" (the + is a separate icon, not part of the text)
    # browser agent confirmed: <button> with text "New project"
    new_proj = page.locator(
        'button:has-text("New project"), '
        ':text("New project"), '
        '[aria-label*="New project" i]'
    ).first

    try:
        new_proj.wait_for(state="visible", timeout=15_000)
        _click(page, new_proj, "+ New project button")
    except PlaywrightTimeoutError:
        raise RuntimeError(
            "Could not find '+ New project' button on Google Flow home.\n"
            "Make sure you are logged in at labs.google.fx/tools/flow."
        )

    # Wait for the new project page to load (URL changes to /project/...)
    page.wait_for_url("**/flow/project/**", timeout=20_000)
    page.wait_for_timeout(2_000)
    log.info(f"✅ New project created: {page.url}")


# ── Phase B: Verify / apply configuration ───────────────────────────────────


def _is_active(btn) -> bool:
    """Return True if a Radix tab is currently active/selected."""
    try:
        aria = btn.get_attribute("aria-selected", timeout=2_000)
        if aria is not None:
            return aria == "true"
        data_state = btn.get_attribute("data-state", timeout=2_000)
        if data_state is not None:
            return data_state == "active"
        classes = btn.get_attribute("class", timeout=2_000) or ""
        return any(tok in classes.lower() for tok in ("active", "selected", "primary"))
    except Exception:
        return False


def _ensure_active(page: Page, label: str):
    """Click the config tab for a known label if it is not already active."""
    selector = _CONFIG_TAB_SELECTOR_BY_LABEL.get(label)
    if not selector:
        raise RuntimeError(f"No config selector mapped for label: {label}")

    btn = page.locator(selector).first
    btn.wait_for(state="visible", timeout=8_000)

    if not _is_active(btn):
        log.info(f"   Activating: {label}")
        _click(page, btn, label)
    else:
        log.info(f"   Already active: {label}")


def _config_popup_visible(page: Page) -> bool:
    """Flow config popup contains Radix tab triggers like VIDEO / FRAMES."""
    try:
        return page.locator(FLOW_SELECTORS["video_tab"]).first.is_visible(timeout=1_000)
    except Exception:
        return False


def _open_config_panel(page: Page):
    """
    The config panel (screenshot 2) may need to be triggered.
    Try clicking the submission / settings button at the bottom right.
    """
    if _config_popup_visible(page):
        return

    # Scratchpad confirms popup is hidden by default; open it from the bottom-right
    # summary button like "Video x1/x2".
    summary_btn = (
        page.locator("button")
        .filter(has_text=re.compile(r"Video[\s\S]*x[1-4]", re.IGNORECASE))
        .first
    )

    if summary_btn.count() > 0 and summary_btn.is_visible():
        _click(page, summary_btn, "config summary trigger")
        if _config_popup_visible(page):
            return

    # Fallbacks if summary text changes.
    fallback_triggers = [
        '[aria-label*="settings" i]',
        '[aria-label*="config" i]',
    ]
    for sel in fallback_triggers:
        el = page.locator(sel).first
        if el.count() > 0 and el.is_visible():
            _click(page, el, "config fallback trigger")
            if _config_popup_visible(page):
                return

    raise RuntimeError("Could not open Flow config popup from project page.")


def verify_and_apply_config(page: Page):
    """
    Verifies / sets: Video, Frames, 16:9, x1, Veo 3.1 - Fast.
    Matches what is visible in screenshot 2.
    """
    log.info("Checking Google Flow configuration...")

    # The config panel pops up when you hover / click the submit area.
    # Make sure it's open.
    _open_config_panel(page)
    page.wait_for_timeout(1_000)

    cfg = REQUIRED_CONFIG

    # 1. Video mode
    _ensure_active(page, cfg["mode"])  # "Video"
    page.wait_for_timeout(500)

    # 2. Frames type  →  triggers Start/End upload zones
    _ensure_active(page, cfg["type"])  # "Frames"
    page.wait_for_timeout(800)

    # 3. Aspect ratio 16:9
    _ensure_active(page, cfg["aspect"])  # "16:9"
    page.wait_for_timeout(500)

    # 4. Count x1
    _ensure_active(page, cfg["count"])  # "x1"
    page.wait_for_timeout(500)

    # 5. Model dropdown — verify text contains "Veo 3.1"
    model_name = cfg["model"]
    dropdown = page.locator(
        '[role="combobox"], select, [aria-haspopup="listbox"]'
    ).first
    try:
        current = dropdown.inner_text(timeout=3_000).strip()
        if model_name not in current:
            log.info(f"   Switching model from '{current}' to '{model_name}'")
            _click(page, dropdown, "model dropdown")
            page.locator(f'[role="option"]:has-text("{model_name}")').click()
            page.wait_for_timeout(POST_CLICK_DELAY)
        else:
            log.info(f"   Model already correct: {current}")
    except Exception as e:
        log.warning(f"   Could not verify model dropdown: {e}")

    log.info("✅ Configuration verified.")


# ── Phase C: Upload frames ───────────────────────────────────────────────────


def _wait_for_upload_complete(page: Page, frame_label: str):
    """
    Wait for the frame image to fully render (100 %).
    The user confirmed the UI shows '100%' when done.
    Falls back to progressive timeouts if the text is not found.
    """
    log.info(f"   Waiting for {frame_label} frame to reach 100 %...")

    strategies = [
        # Strategy 1: explicit 100% text appears (most reliable per user)
        lambda: page.locator(':text("100%"), :text-matches("100\\s*%")').wait_for(
            timeout=IMAGE_RENDER_TIMEOUT
        ),
        # Strategy 2: any loading/progress spinner disappears
        lambda: page.wait_for_function(
            """() => !document.querySelector(
                '[class*="loading"], [class*="progress"], [class*="spinner"]'
            )""",
            timeout=IMAGE_RENDER_TIMEOUT,
        ),
    ]

    for i, strategy in enumerate(strategies, 1):
        try:
            strategy()
            log.info(f"   ✅ {frame_label} frame upload complete (strategy {i}).")
            page.wait_for_timeout(2_000)  # extra buffer after 100%
            return
        except Exception:
            pass

    # Fallback: fixed generous wait
    log.warning(
        f"   ⚠  Could not detect 100% for {frame_label} frame. "
        f"Waiting 20 s as fallback..."
    )
    page.wait_for_timeout(20_000)


def upload_frame(page: Page, frame_label: str, image_path: Path):
    """
    Upload one frame (Start or End) via the asset picker overlay.

    Flow per screenshot 3:
      1. Click the "Start" or "End" button in the bottom input area.
      2. Asset picker overlay opens (shows "Upload image" at bottom-left).
      3. Click "Upload image" → system file-chooser opens.
      4. Select the local image file.
      5. Wait for 100 % render.
    """
    log.info(f"Uploading {frame_label} frame: {image_path.name}")

    # 1. Click Start / End in the bottom input bar
    frame_btn = page.locator(
        f'button:has-text("{frame_label}"), '
        f'[aria-label="{frame_label}" i], '
        f'[data-frame="{frame_label.lower()}"], '
        f'div:text-is("{frame_label}")'
    ).first
    _click(page, frame_btn, f"{frame_label} button")

    # 2. Wait for the asset picker overlay (screenshot 3)
    upload_text = page.locator(':text("Upload image")')
    try:
        upload_text.wait_for(state="visible", timeout=10_000)
    except PlaywrightTimeoutError:
        raise RuntimeError(
            f"Asset picker did not open after clicking '{frame_label}'.\n"
            "Check that 'Frames' mode is active in the config panel."
        )

    # 3. Click "Upload image" and intercept file chooser
    log.info(f"   Clicking 'Upload image' for {frame_label}...")
    with page.expect_file_chooser(timeout=10_000) as fc_info:
        upload_text.click()

    file_chooser = fc_info.value
    file_chooser.set_files(str(image_path))
    log.info(f"   File selected: {image_path.name}")

    # 4. Wait for the render to complete
    _wait_for_upload_complete(page, frame_label)


# ── Phase D: Paste prompt and submit ────────────────────────────────────────


def paste_prompt_and_submit(page: Page, prompt: str):
    """
    Paste the full prompt text into the bottom input area and press Enter.

    Uses pyperclip + Ctrl+V for reliability with long text blocks.
    Falls back to fill() if clipboard fails.
    """
    log.info(f"Pasting prompt ({len(prompt):,} chars)...")

    prompt_box = page.locator(FLOW_SELECTORS["prompt_box"]).first
    try:
        prompt_box.wait_for(state="visible", timeout=10_000)
    except PlaywrightTimeoutError:
        # Fallback in case Flow changes textbox role/markup.
        prompt_box = page.locator(
            'textarea[placeholder*="create" i], '
            '[contenteditable="true"], '
            'div[placeholder*="create" i], '
            'input[placeholder*="create" i]'
        ).first
        prompt_box.wait_for(state="visible", timeout=10_000)

    prompt_box.click()
    page.wait_for_timeout(300)

    # Clear existing text in the contenteditable prompt box.
    prompt_box.press("Control+a")
    page.wait_for_timeout(150)
    page.keyboard.press("Delete")
    page.wait_for_timeout(150)

    prompt = prompt.strip()
    prompt_snippet = prompt[:80]

    def _prompt_contains_snippet() -> bool:
        try:
            current = (
                (prompt_box.inner_text(timeout=2_000) or "")
                .replace("\ufeff", "")
                .strip()
            )
            return bool(current) and prompt_snippet in current
        except Exception:
            return False

    # Method 1: fill() is usually reliable for contenteditable nodes.
    try:
        prompt_box.fill(prompt)
        page.wait_for_timeout(350)
    except Exception as e:
        log.warning(f"   prompt_box.fill() failed: {e}")

    # Method 2: clipboard paste fallback if fill() did not stick.
    if not _prompt_contains_snippet():
        try:
            pyperclip.copy(prompt)
            prompt_box.press("Control+v")
            page.wait_for_timeout(500)
            log.info("   Prompt inserted via clipboard paste fallback.")
        except Exception as e:
            log.warning(f"   Clipboard paste failed ({e}).")

    # Method 3: direct typing fallback.
    if not _prompt_contains_snippet():
        prompt_box.click()
        prompt_box.type(prompt, delay=1)
        page.wait_for_timeout(500)

    if not _prompt_contains_snippet():
        raise RuntimeError("Prompt text was not inserted into Flow input box.")

    log.info("   Prompt verified in input box.")

    # Submit generation. Prefer explicit Create/arrow action, then Enter fallback.
    submit_btn = page.locator(
        'button:has-text("Create"), '
        'button:has-text("arrow_forward"), '
        '[aria-label*="create" i]'
    ).first

    try:
        if submit_btn.count() > 0 and submit_btn.is_visible():
            _click(page, submit_btn, "Create submit button")
        else:
            log.info("   Create button not visible, submitting via Enter key...")
            prompt_box.press("Enter")
    except Exception:
        # If button click fails due transient UI state, Enter is a safe fallback.
        prompt_box.press("Enter")

    log.info("✅ Prompt submitted.")


# ── Phase E: Wait for video and download at 1080p ───────────────────────────


def _find_candidate_more_buttons(page: Page) -> list:
    """
    Return visible 'more' menu buttons likely belonging to media cards,
    not the top app header controls.
    """
    loc = page.locator(
        'button:has-text("more_vert"), '
        'button[aria-label*="more" i], '
        'button[title*="more" i]'
    )

    candidates = []
    try:
        count = min(loc.count(), 25)
    except Exception:
        return []

    for i in range(count):
        btn = loc.nth(i)
        try:
            if not btn.is_visible(timeout=300):
                continue
            box = btn.bounding_box()
            if not box:
                continue

            # Header controls are near the top edge. Media card controls sit lower.
            if box.get("y", 0) < 70:
                continue

            candidates.append(btn)
        except Exception:
            continue

    return candidates


def _open_download_submenu(page: Page) -> bool:
    """Try available media-card 3-dot buttons until Download becomes visible."""
    for btn in _find_candidate_more_buttons(page):
        try:
            _click(page, btn, "candidate 3-dot menu")
            download_item = page.locator(':text-matches("^Download$", "i")').first
            if download_item.count() > 0 and download_item.is_visible(timeout=1_200):
                _click(page, download_item, "Download menu item")
                return True
            page.keyboard.press("Escape")
            page.wait_for_timeout(250)
        except Exception:
            try:
                page.keyboard.press("Escape")
                page.wait_for_timeout(200)
            except Exception:
                pass
            continue

    return False


def wait_and_download_1080p(page: Page, save_path: Path):
    """
    Polls until the generated video is ready (3-dot button visible),
    then downloads it at 1080p resolution.

    Per screenshot 4:
      3-dot (⋮) → "Download" → sub-menu → "1080p" (Upscaled)
    """
    log.info(
        f"Waiting for video generation (up to {GENERATION_TIMEOUT // 60_000} min)..."
    )

    deadline = time.time() + GENERATION_TIMEOUT / 1_000
    download_menu_opened = False

    while time.time() < deadline:
        if _open_download_submenu(page):
            download_menu_opened = True
            break
        log.info("   Still generating... checking again in 5 s")
        page.wait_for_timeout(POLL_INTERVAL)

    if not download_menu_opened:
        raise TimeoutError(
            f"Video not ready after {GENERATION_TIMEOUT // 60_000} minutes.\n"
            "Consider increasing GENERATION_TIMEOUT in config.py."
        )

    log.info("✅ Video generation complete. Starting download...")

    # Sub-menu opens — click "1080p"
    resolution_item = page.locator(
        ':text-matches("^1080p$", "i"), '
        ':text-matches("^1080p\\b", "i"), '
        '[data-quality="1080p"]'
    ).first
    resolution_item.wait_for(state="visible", timeout=5_000)

    # Intercept the file download and save it
    save_path.parent.mkdir(parents=True, exist_ok=True)
    log.info(f"   Saving video to: {save_path}")

    with page.expect_download(timeout=120_000) as dl_info:
        _click(page, resolution_item, "1080p resolution")

    download = dl_info.value
    download.save_as(str(save_path))
    log.info(f"✅ Video saved → {save_path}")
    return save_path


# ── Phase F: Full row pipeline ───────────────────────────────────────────────


def process_row(page: Page, row: dict) -> Path:
    """
    Processes one table row end-to-end:
      1. Create new project  (fresh start — screenshot 5)
      2. Configure settings  (screenshot 2)
      3. Upload start frame  → wait 100%
      4. Upload end frame    → wait 100%
      5. Paste prompt + Enter
      6. Wait for video      → 3-dot → Download → 1080p  (screenshot 4)
      7. Return saved path
    """
    from datetime import datetime

    row_num = row["row_num"]
    log.info(f"\n{'=' * 60}")
    log.info(f"Processing row {row_num}")
    log.info(f"{'=' * 60}")

    # Step 1: New project
    create_new_project(page)

    # Step 2: Config
    verify_and_apply_config(page)

    # Step 3 & 4: Upload frames
    upload_frame(page, "Start", row["local_images"][0])
    upload_frame(page, "End", row["local_images"][1])

    # Step 5: Prompt
    paste_prompt_and_submit(page, row["prompt"])

    # Step 6: Wait and download
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    video_name = VIDEO_NAME_TEMPLATE.format(row_num=row_num, timestamp=timestamp)
    save_path = VIDEOS_DIR / video_name

    wait_and_download_1080p(page, save_path)

    log.info(f"✅ Row {row_num} complete → {save_path}")
    return save_path
