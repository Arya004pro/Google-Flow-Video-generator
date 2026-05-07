"""
modules/google_flow_automation.py
â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
All UI interaction with Google Flow (labs.google.fx/tools/flow).

Key behaviours implemented (per user spec / screenshots):

  Screenshot 5 â€” Home page:
    â€¢ Always click "+ New project" before starting each row.

  Screenshot 2 â€” Config panel:
    â€¢ Ensure Video / Frames / 16:9 / x1 / Veo 3.1 - Fast are active.
    â€¢ The config panel appears after a new project opens.

  Screenshot 3 â€” Frame upload overlay:
    â€¢ Click "Start" â†’ overlay opens â†’ click "Upload image" â†’ file chooser.
    â€¢ Wait for the UI to show 100 % render before moving on.
    â€¢ Repeat for "End".

  User requirement:
    â€¢ After BOTH frames are 100 %, paste the prompt and press Enter.

  Screenshot 4 â€” Download:
    â€¢ After video is generated, click the 3-dot (â‹®) menu on the video card.
    â€¢ Click "Download" â†’ sub-menu opens.
    â€¢ Click "1080p" to download at upscaled 1080p resolution.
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


# â”€â”€ Helper: robust click â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


def _click(page: Page, locator, label: str = ""):
    """Click a locator and wait POST_CLICK_DELAY ms."""
    locator.click()
    page.wait_for_timeout(POST_CLICK_DELAY)


_CONFIG_TAB_SELECTOR_BY_LABEL = {
    "Video": FLOW_SELECTORS["video_tab"],
    "Frames": FLOW_SELECTORS["frames_tab"],
    "16:9": FLOW_SELECTORS["landscape_tab"],
    "9:16": FLOW_SELECTORS["portrait_tab"],
    "x1": FLOW_SELECTORS["count_x1_tab"],
}


# â”€â”€ Phase A: Create new project â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


def create_new_project(page: Page):
    """
    Navigate to Flow home (screenshot 5) and click '+ New project'.
    Always do this before processing each row for a clean slate.
    """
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
    log.info("[OK] New project created")


# â”€â”€ Phase B: Verify / apply configuration â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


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
    btn = None
    if selector:
        candidate = page.locator(selector).first
        try:
            candidate.wait_for(state="visible", timeout=3_000)
            btn = candidate
        except Exception:
            btn = None

    if btn is None:
        # Fallback by visible tab text (covers UI DOM id changes).
        text_candidate = page.locator('button[role="tab"]').filter(has_text=label).first
        text_candidate.wait_for(state="visible", timeout=8_000)
        btn = text_candidate

    if not _is_active(btn):
        _click(page, btn, label)
        log.info(f"   Config corrected: {label}")
        return True
    return False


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

    # Preferred: bottom-right chip near the chat box (e.g., "Video 1x").
    summary_candidates = page.locator("button").filter(
        has_text=re.compile(r"(video|x[1-4])", re.IGNORECASE)
    )
    best_idx = None
    best_score = -1.0
    try:
        count = min(summary_candidates.count(), 20)
    except Exception:
        count = 0
    for i in range(count):
        btn = summary_candidates.nth(i)
        try:
            if not btn.is_visible(timeout=200):
                continue
            box = btn.bounding_box()
            if not box:
                continue
            # Prefer lower-right controls.
            score = float(box.get("x", 0)) + float(box.get("y", 0))
            if score > best_score:
                best_score = score
                best_idx = i
        except Exception:
            continue

    if best_idx is not None:
        _click(page, summary_candidates.nth(best_idx), "config bottom-right trigger")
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


def _quick_config_looks_ready(page: Page) -> bool:
    """
    Fast no-popup check:
    If Start/End chips are already visible, config is effectively usable.
    """
    start_btn = page.locator(
        'button:has-text("Start"), [aria-label="Start" i], div:text-is("Start")'
    ).first
    end_btn = page.locator(
        'button:has-text("End"), [aria-label="End" i], div:text-is("End")'
    ).first
    try:
        return start_btn.is_visible(timeout=500) and end_btn.is_visible(timeout=500)
    except Exception:
        return False


def verify_and_apply_config(page: Page):
    """
    Verifies / sets: Video, Frames, required aspect ratio, x1, Veo 3.1 - Fast.
    Matches what is visible in screenshot 2.
    """
    if _quick_config_looks_ready(page):
        log.info("[OK] Quick-check passed for frame mode. Validating config values.")

    # Always validate required config values (including portrait/landscape aspect).
    _open_config_panel(page)
    page.wait_for_timeout(700)

    cfg = REQUIRED_CONFIG

    # 1. Video mode
    changed = False
    changed = _ensure_active(page, cfg["mode"]) or changed  # "Video"
    page.wait_for_timeout(500)

    # 2. Frames type  â†’  triggers Start/End upload zones
    changed = _ensure_active(page, cfg["type"]) or changed  # "Frames"
    page.wait_for_timeout(800)

    # 3. Aspect ratio (e.g., 9:16 portrait / 16:9 landscape)
    changed = _ensure_active(page, cfg["aspect"]) or changed
    page.wait_for_timeout(500)

    # 4. Count x1
    changed = _ensure_active(page, cfg["count"]) or changed  # "x1"
    page.wait_for_timeout(500)

    # 5. Model dropdown â€” verify text contains "Veo 3.1"
    model_name = cfg["model"]
    dropdown = page.locator(
        '[role="combobox"], select, [aria-haspopup="listbox"]'
    ).first
    try:
        current = dropdown.inner_text(timeout=3_000).strip()
        if model_name not in current:
            _click(page, dropdown, "model dropdown")
            page.locator(f'[role="option"]:has-text("{model_name}")').click()
            page.wait_for_timeout(POST_CLICK_DELAY)
            changed = True
    except Exception as e:
        log.warning(f"Could not verify model: {e}")

    if changed:
        log.info("[OK] Configuration verified and corrected.")
    else:
        log.info("[OK] Configuration already correct.")


# â”€â”€ Phase C: Upload frames â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


def _wait_for_upload_complete(page: Page, frame_label: str, image_name: str):
    """
    Wait for a frame upload to be accepted by Flow.

    Some Flow builds do not expose a stable progress percentage in the DOM,
    so we verify using practical UI signals and avoid long blind waits.
    """

    strategies = [
        # Uploaded asset name appears in the asset panel.
        lambda: page.locator(f':text-is("{image_name}")').first.wait_for(
            state="visible",
            timeout=35_000,
        ),
        # Asset picker closes after file is accepted.
        lambda: page.locator(':text("Upload image")').first.wait_for(
            state="hidden",
            timeout=25_000,
        ),
        # Fallback for UIs that still show percentage text.
        lambda: page.locator(':text("100%"), :text-matches("100\\s*%")').wait_for(
            state="visible",
            timeout=min(IMAGE_RENDER_TIMEOUT, 45_000),
        ),
    ]

    for i, strategy in enumerate(strategies, 1):
        try:
            strategy()
            log.info(f"[OK] {frame_label} frame uploaded")
            page.wait_for_timeout(600)
            return
        except Exception:
            pass

    # Fallback: short buffer so we don't stall for minutes.
    log.warning(
        f"   [WARN] Could not confirm {frame_label} frame upload via UI signals. "
        f"Proceeding after a short buffer."
    )
    page.wait_for_timeout(2_000)


def upload_frame(page: Page, frame_label: str, image_path: Path):
    """
    Upload one frame (Start or End) via the asset picker overlay.

    Flow per screenshot 3:
      1. Click the "Start" or "End" button in the bottom input area.
      2. Asset picker overlay opens (shows "Upload image" at bottom-left).
      3. Click "Upload image" â†’ system file-chooser opens.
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
    with page.expect_file_chooser(timeout=10_000) as fc_info:
        upload_text.click()

    file_chooser = fc_info.value
    file_chooser.set_files(str(image_path))

    # 4. Wait for the render to complete
    _wait_for_upload_complete(page, frame_label, image_path.name)


# â”€â”€ Phase D: Paste prompt and submit â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


def paste_prompt_and_submit(page: Page, prompt: str):
    """
    Paste the full prompt text into the bottom input area and press Enter.

    Uses pyperclip + Ctrl+V for reliability with long text blocks.
    Falls back to fill() if clipboard fails.
    """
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
        except Exception as e:
            log.warning(f"   Clipboard paste failed ({e}).")

    # Method 3: direct typing fallback.
    if not _prompt_contains_snippet():
        prompt_box.click()
        prompt_box.type(prompt, delay=1)
        page.wait_for_timeout(500)

    if not _prompt_contains_snippet():
        raise RuntimeError("Prompt text was not inserted into Flow input box.")

    # Keep prompt visible briefly so the operator can see it before submit.
    page.wait_for_timeout(3000)

    # Submit generation. Prefer explicit Create/arrow action, then Enter fallback.
    submit_btn = page.locator(
        'button:has-text("Create"), '
        'button:has-text("arrow_forward"), '
        '[aria-label*="create" i]'
    ).first

    try:
        if submit_btn.count() > 0 and submit_btn.is_visible():
            _click(page, submit_btn)
        else:
            prompt_box.press("Enter")
    except Exception:
        # If button click fails due transient UI state, Enter is a safe fallback.
        prompt_box.press("Enter")

    log.info("[OK] Prompt submitted.")


# â”€â”€ Phase E: Wait for video and download at 1080p â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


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

            bid = ""
            try:
                bid = btn.get_attribute("id", timeout=200) or ""
            except Exception:
                pass

            signature = (
                f"{bid}|{int(box.get('x', 0))}|{int(box.get('y', 0))}|"
                f"{int(box.get('width', 0))}|{int(box.get('height', 0))}"
            )

            candidates.append(
                {"locator": btn, "signature": signature, "y": box.get("y", 0)}
            )
        except Exception:
            continue

    return candidates


def _reveal_media_card_controls(page: Page):
    """Hover likely media tiles to reveal hidden card action buttons (including â‹®)."""
    media = page.locator("video, img")
    try:
        count = min(media.count(), 40)
    except Exception:
        return

    hovered = 0
    for i in range(count - 1, -1, -1):
        tile = media.nth(i)
        try:
            if not tile.is_visible(timeout=200):
                continue
            box = tile.bounding_box()
            if not box:
                continue
            if (
                box.get("y", 0) < 70
                or box.get("width", 0) < 120
                or box.get("height", 0) < 80
            ):
                continue

            tile.hover()
            page.wait_for_timeout(150)
            hovered += 1
            if hovered >= 4:
                return
        except Exception:
            continue


def _visible_more_button_signatures(page: Page) -> set[str]:
    """Get signatures for visible media-card 3-dot buttons."""
    sigs = {c["signature"] for c in _find_candidate_more_buttons(page)}
    if sigs:
        return sigs
    _reveal_media_card_controls(page)
    return {c["signature"] for c in _find_candidate_more_buttons(page)}


def _find_icon_action_buttons(page: Page) -> list[dict]:
    """
    Fallback discovery for icon-only action buttons on media cards.
    Used when the 3-dot button has no stable text/aria attributes.
    """
    out = []
    buttons = page.locator("button")
    try:
        count = min(buttons.count(), 120)
    except Exception:
        return out

    for i in range(count):
        btn = buttons.nth(i)
        try:
            if not btn.is_visible(timeout=150):
                continue
            box = btn.bounding_box()
            if not box:
                continue
            x = float(box.get("x", 0))
            y = float(box.get("y", 0))
            w = float(box.get("width", 0))
            h = float(box.get("height", 0))
            if y < 70:
                continue
            if w > 80 or h > 80 or w < 18 or h < 18:
                continue
            text = ""
            aria = ""
            title = ""
            try:
                text = (btn.inner_text(timeout=100) or "").strip().lower()
            except Exception:
                pass
            try:
                aria = (btn.get_attribute("aria-label", timeout=100) or "").strip().lower()
            except Exception:
                pass
            try:
                title = (btn.get_attribute("title", timeout=100) or "").strip().lower()
            except Exception:
                pass
            joined = f"{text} {aria} {title}"
            # Skip obvious non-menu actions.
            if any(k in joined for k in ("download", "share", "favorite", "like", "start", "end", "create")):
                continue
            signature = f"icon|{int(x)}|{int(y)}|{int(w)}|{int(h)}"
            out.append({"locator": btn, "signature": signature, "x": x, "y": y})
        except Exception:
            continue

    # Prefer right-most upper controls on media cards where kebab usually lives.
    out.sort(key=lambda c: (c["x"], -c["y"]), reverse=True)
    return out


def _is_video_filename(name: str | None) -> bool:
    if not name:
        return False
    lower = name.lower()
    return lower.endswith((".mp4", ".webm", ".mov", ".mkv"))


def _open_download_submenu(
    page: Page,
    preferred_signatures: set[str] | None = None,
    excluded_signatures: set[str] | None = None,
):
    """
    Try available media-card 3-dot buttons until Download is triggered.
    Returns (opened, direct_download_obj, used_signature).
    """
    excluded_signatures = excluded_signatures or set()

    candidates = _find_candidate_more_buttons(page)
    if not candidates:
        _reveal_media_card_controls(page)
        candidates = _find_candidate_more_buttons(page)
    if not candidates:
        candidates = _find_icon_action_buttons(page)

    ordered = candidates
    if preferred_signatures:
        preferred = [c for c in candidates if c["signature"] in preferred_signatures]
        others = [c for c in candidates if c["signature"] not in preferred_signatures]
        ordered = preferred + others

    for item in ordered:
        if item["signature"] in excluded_signatures:
            continue

        btn = item["locator"]
        try:
            _click(page, btn, "candidate 3-dot menu")
            download_item = page.locator(':text-matches("^Download$", "i")').first
            if download_item.count() > 0 and download_item.is_visible(timeout=3_000):
                # Many UIs show the quality submenu on hover.
                try:
                    download_item.hover()
                    page.wait_for_timeout(250)
                    quick_res = page.locator(
                        ':text-matches("1080p|720p|270p", "i")'
                    ).first
                    quick_res.wait_for(state="visible", timeout=2_000)
                    return True, None, item["signature"]
                except Exception:
                    pass

                _click(page, download_item, "Download menu item")

                # If resolution menu appears, caller will handle quality selection.
                quick_res = page.locator(':text-matches("1080p|720p|270p", "i")').first
                try:
                    quick_res.wait_for(state="visible", timeout=2_500)
                    return True, None, item["signature"]
                except Exception:
                    pass

                # Some cards trigger direct download without quality submenu.
                try:
                    direct = page.wait_for_event("download", timeout=4_000)
                    return True, direct, item["signature"]
                except Exception:
                    return True, None, item["signature"]
            page.keyboard.press("Escape")
            page.wait_for_timeout(250)
        except Exception:
            try:
                page.keyboard.press("Escape")
                page.wait_for_timeout(200)
            except Exception:
                pass
            continue

    return False, None, None


def _upscaling_visible(page: Page) -> bool:
    """Detect Flow upscaling toast/state after selecting high-res download."""
    toast = page.locator(':text-matches("Upscaling", "i")').first
    try:
        return toast.is_visible(timeout=200)
    except Exception:
        return False


def _download_from_resolution_menu(page: Page, save_path: Path) -> bool:
    """
    Select 1080p first and wait long enough for upscaled download creation.
    Falls back only if 1080p is not visible in the submenu.
    """
    selectors_by_quality = [
        ("1080p", ':text-matches("^1080p$", "i"), [data-quality="1080p"]'),
        ("720p", ':text-matches("^720p$", "i"), [data-quality="720p"]'),
        ("270p", ':text-matches("^270p$", "i"), [data-quality="270p"]'),
    ]

    def _visible_resolution_options(selector: str) -> list:
        locs = page.locator(selector)
        try:
            count = min(locs.count(), 8)
        except Exception:
            return []
        visible = []
        for i in range(count):
            opt = locs.nth(i)
            try:
                if not opt.is_visible(timeout=250):
                    continue
                box = opt.bounding_box()
                if not box:
                    continue
                visible.append((opt, box))
            except Exception:
                continue
        # Prefer right-most submenu entry from the active card menu.
        visible.sort(
            key=lambda item: (item[1].get("x", 0), item[1].get("y", 0)),
            reverse=True,
        )
        return visible

    for quality, selector in selectors_by_quality:
        options = _visible_resolution_options(selector)
        if not options:
            continue

        if quality == "1080p":
            log.info("1080p option visible. Selecting 1080p download.")
        else:
            log.warning(f"1080p not visible; falling back to {quality}.")

        for option, _box in options:
            try:
                try:
                    with page.expect_download(timeout=30_000) as dl_info:
                        _click(page, option, f"{quality} resolution")
                    download = dl_info.value
                except PlaywrightTimeoutError:
                    # 1080p upscaling often starts download after a delay.
                    if quality == "1080p":
                        download = page.wait_for_event("download", timeout=300_000)
                    elif not _upscaling_visible(page):
                        continue
                    else:
                        download = page.wait_for_event("download", timeout=120_000)

                suggested = download.suggested_filename or ""
                if not _is_video_filename(suggested):
                    log.warning(
                        f"Downloaded non-video file from {quality} option ({suggested}). Retrying..."
                    )
                    continue

                save_path.parent.mkdir(parents=True, exist_ok=True)
                download.save_as(str(save_path))
                log.info(f"[OK] Video saved -> {save_path}")
                return True
            except Exception:
                continue

    return False


def _output_ready_now(page: Page, baseline_menu_signatures: set[str]) -> bool:
    """True when a new output-card menu appears after submit."""
    current_sigs = _visible_more_button_signatures(page)
    new_sigs = {sig for sig in current_sigs if sig not in baseline_menu_signatures}
    return bool(new_sigs)


def _preferred_output_signatures(
    page: Page, baseline_menu_signatures: set[str]
) -> set[str]:
    """Prefer output cards that appeared after submit."""
    current_sigs = _visible_more_button_signatures(page)
    new_sigs = {sig for sig in current_sigs if sig not in baseline_menu_signatures}
    return new_sigs or current_sigs


def _generation_progress_visible(page: Page) -> bool:
    """Return True while Flow visibly shows in-progress generation percentage."""
    try:
        has_percent = page.evaluate(
            """() => {
                const re = /\\b((?:[1-9]?\\d)|100)%\\b/;
                const nodes = Array.from(document.querySelectorAll('body *'));
                for (const el of nodes) {
                    const style = window.getComputedStyle(el);
                    if (style.display === 'none' || style.visibility === 'hidden' || Number(style.opacity) === 0) {
                        continue;
                    }
                    const rect = el.getBoundingClientRect();
                    if (!rect || rect.width < 2 || rect.height < 2) {
                        continue;
                    }
                    const txt = (el.textContent || '').trim();
                    if (txt && re.test(txt)) {
                        return true;
                    }
                }
                return false;
            }"""
        )
        if has_percent:
            return True
    except Exception:
        pass

    generic_progress = page.locator(
        '[role="progressbar"], [aria-label*="generating" i], [aria-label*="processing" i]'
    )
    try:
        return generic_progress.first.is_visible(timeout=150)
    except Exception:
        return False


def wait_and_download_1080p(
    page: Page,
    save_path: Path,
    *,
    submitted_at: float,
    baseline_menu_signatures: set[str],
):
    """
    Polls until the generated video is ready (3-dot button visible),
    then downloads it at 1080p resolution.

    Per screenshot 4:
      3-dot (⋮) -> "Download" -> sub-menu -> "1080p" (Upscaled)
    """
    log.info("Waiting for video generation...")

    deadline = time.time() + GENERATION_TIMEOUT / 1_000
    min_guard_seconds = 5
    fast_poll_ms = min(POLL_INTERVAL, 1_000)
    cooldown_until: dict[str, float] = {}
    output_detected_logged = False
    attempted_cards: set[str] = set()

    while time.time() < deadline:
        elapsed = time.time() - submitted_at
        output_ready = _output_ready_now(page, baseline_menu_signatures)
        preferred_now = _preferred_output_signatures(page, baseline_menu_signatures)

        now = time.time()
        excluded = {sig for sig, until in cooldown_until.items() if until > now}
        preferred = {sig for sig in preferred_now if sig not in excluded}

        if _generation_progress_visible(page) and not output_ready:
            page.wait_for_timeout(fast_poll_ms)
            continue

        if elapsed < min_guard_seconds and not output_ready:
            page.wait_for_timeout(fast_poll_ms)
            continue

        if output_ready and not output_detected_logged:
            log.info("Output detected. Attempting download now.")
            output_detected_logged = True

        opened, direct_download, used_signature = _open_download_submenu(
            page,
            preferred_signatures=preferred,
            excluded_signatures=excluded,
        )
        if opened:
            if used_signature:
                attempted_cards.add(used_signature)
            if direct_download is not None:
                suggested = direct_download.suggested_filename or ""
                if not _is_video_filename(suggested):
                    log.warning(
                        f"   Direct download was not a video ({suggested}); trying another card."
                    )
                    if used_signature:
                        cooldown_until[used_signature] = time.time() + 8
                    continue

                save_path.parent.mkdir(parents=True, exist_ok=True)
                direct_download.save_as(str(save_path))
                log.info("[OK] Video saved via direct Download action.")
                return save_path

            if _download_from_resolution_menu(page, save_path):
                return save_path

            log.info(
                "   Download menu opened, but no usable resolution video download found. Trying another card..."
            )
            if used_signature:
                cooldown_until[used_signature] = time.time() + 8
            try:
                page.keyboard.press("Escape")
                page.wait_for_timeout(200)
            except Exception:
                pass
            page.wait_for_timeout(fast_poll_ms)
            continue

        page.wait_for_timeout(fast_poll_ms)

    raise TimeoutError(
        f"Video not ready/downloadable after {GENERATION_TIMEOUT // 60_000} minutes.\n"
        f"Tried {len(attempted_cards)} candidate output cards."
    )


# —— Phase F: Full row pipeline ———————————————————————————————————————————————————————


def process_row(page: Page, row: dict) -> Path:
    """
    Processes one table row end-to-end:
      1. Create new project  (fresh start — screenshot 5)
      2. Configure settings  (screenshot 2)
      3. Upload start frame  -> wait 100%
      4. Upload end frame    -> wait 100%
      5. Paste prompt + Enter
      6. Wait for video      -> 3-dot -> Download -> 1080p  (screenshot 4)
      7. Return saved path
    """
    from datetime import datetime

    row_num = row["row_num"]
    log.info(f"\nProcessing row {row_num}...")

    # Step 1: New project
    create_new_project(page)

    # Step 2: Config
    verify_and_apply_config(page)

    # Step 3 & 4: Upload frames
    upload_frame(page, "Start", row["local_images"][0])
    upload_frame(page, "End", row["local_images"][1])

    # Baseline menu signatures before submit; used to detect only new outputs.
    baseline_menu_signatures = _visible_more_button_signatures(page)

    # Step 5: Prompt
    paste_prompt_and_submit(page, row["prompt"])
    submitted_at = time.time()

    # Step 6: Wait and download
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    video_name = VIDEO_NAME_TEMPLATE.format(row_num=row_num, timestamp=timestamp)
    save_path = VIDEOS_DIR / video_name

    wait_and_download_1080p(
        page,
        save_path,
        submitted_at=submitted_at,
        baseline_menu_signatures=baseline_menu_signatures,
    )

    log.info(f"[OK] Row {row_num}: Video saved to {save_path.name}")
    return save_path
