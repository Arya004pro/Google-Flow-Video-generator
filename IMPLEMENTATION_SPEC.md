# Google Flow Video Generation — Automation System Spec

> **How to use this document**: Read it fully before writing any code. Refer to the attached images wherever `[IMAGE: ...]` tags appear — those images show the exact UI you are automating. Build the project in the order of phases described. Do not skip the configuration verification step.

---

## Project Overview

This system automates the following workflow end-to-end:

1. Connects to an **already-running Brave browser** (no new browser launch, no re-login)
2. Opens the **Google Docs tab** and extracts a table containing image pairs and prompt text
3. Downloads the images locally into an `images/` folder
4. Switches to the **Google Flow tab** and verifies that the correct configuration is active
5. For each table row: uploads the two images as Start/End frames, pastes the prompt, submits, waits for the video to generate, and downloads it
6. Saves each generated video to `D:\Video Generator\videos\`

---

## Reference Images

The following images are attached to this prompt. Study them carefully before implementing any UI interaction logic.

### IMAGE 1 — Google Docs Table Structure
> `[Attach: google_docs_table.png]`

This shows the Google Docs document your coworker has shared. Note the following from this image:
- The table has **3 columns**: `no` (row number), `image` (contains the frame images), `prompt` (contains the full generation prompt text)
- The `image` column contains **two images per row** — the first image is the **Start frame** and the second is the **End frame**
- The `prompt` column contains a **long block of text** — it must be copied in full, exactly as written, with no truncation
- Row 1 is a **header row** and must be skipped during extraction
- Each subsequent row represents **one video to generate**

Use this image to understand the DOM/API structure you need to parse from Google Docs.

---

### IMAGE 2 — Google Flow Interface & Configuration Panel
> `[Attach: google_flow_config.png]`

This shows the Google Flow tool at `labs.google.fx/tools/flow`. Note the following from this image:
- The tool is open at the **project view** (dark background interface)
- A **configuration popup/panel** is visible with these exact settings that must be active before any generation:
  - Mode buttons: `Image` | **`Video`** ← this one must be selected
  - Type buttons: `Frames` | `Ingredients` ← **`Frames`** must be selected
  - Aspect ratio: **`9:16`** | `16:9` ← **`16:9`** must be selected (landscape)
  - Count: **`x1`** | `x2` | `x3` | `x4` ← **`x1`** must be selected
  - Model dropdown: **`Veo 3.1 - Fast`** must be selected
- The generation cost shown is **20 credits per video**
- The submit button reads **`Video 🎬 x1 →`**
- The prompt input box reads *"What do you want to create?"*

> **IMPORTANT**: When `Frames` is selected, the interface shows a **Start frame** upload zone and an **End frame** upload zone. These upload zones are what you will interact with to upload the two images from each Google Docs row. See IMAGE 3 for how this looks.

---

### IMAGE 3 — Google Flow Frames Upload State
> `[Attach: google_flow_frames_upload.png]` ← **YOU NEED TO TAKE THIS SCREENSHOT**

**Take this screenshot yourself**: With the Google Flow tab open and `Frames` selected in the config panel, take a screenshot showing:
- The **Start** frame upload zone (left side)
- The **End** frame upload zone (right side)  
- Any file input buttons or drag-drop zones visible

This image is critical for the implementor to know the exact selectors to target for uploading images.

---

### IMAGE 4 — Google Flow After Video Generation (Download State)
> `[Attach: google_flow_download.png]` ← **YOU NEED TO TAKE THIS SCREENSHOT**

**Take this screenshot yourself**: After a video has been generated, take a screenshot showing:
- The generated video preview
- The **Download button** (exact text and position)
- Any "generating..." or progress indicator that appears while waiting (helps the implementor know what to poll for)

This image is critical for writing the polling and download logic.

---

### IMAGE 5 — Google Flow Prompt Input Area (Zoomed)
> `[Attach: google_flow_prompt_zoomed.png]` ← **OPTIONAL BUT RECOMMENDED**

**Take this screenshot yourself**: Zoom into the bottom of the Google Flow interface showing:
- The text input / textarea where the prompt is typed
- The submit/enter button
- Any character limit indicator

---

## Tech Stack

| Concern | Choice | Reason |
|---|---|---|
| Browser automation | `playwright` (Python) | Native CDP attach to running browser |
| Google Docs parsing | `google-api-python-client` | Structured API, more reliable than DOM scraping |
| HTTP downloads | `requests` | Image downloading from Google's CDN |
| File management | `pathlib` | Cross-platform paths |
| Config | `python-dotenv` | Keep secrets out of code |

---

## Project Structure

Build exactly this folder layout. Do not deviate.

```
D:\Video Generator\
│
├── main.py                    ← Entry point. Orchestrates all phases.
├── config.py                  ← All constants, paths, selectors, timeouts.
├── requirements.txt           ← All pip dependencies.
├── .env                       ← GOOGLE_DOC_ID, credentials path. Git-ignored.
├── credentials.json           ← Google OAuth credentials (from Cloud Console).
├── token.json                 ← Auto-generated after first OAuth login. Git-ignored.
│
├── modules/
│   ├── __init__.py
│   ├── browser.py             ← CDP attach, tab finder.
│   ├── docs_extractor.py      ← Google Docs API calls, image + prompt extraction.
│   ├── flow_controller.py     ← Config verification, frame upload, prompt paste, submit.
│   └── downloader.py          ← Video download, file naming, save logic.
│
├── images/                    ← Downloaded frame images (auto-created at runtime).
│   └── .gitkeep
│
├── videos/                    ← Generated videos (auto-created at runtime).
│   └── .gitkeep
│
└── logs/
    ├── run.log                ← Full run log with timestamps.
    └── failed_rows.json       ← Rows that failed, for selective rerun.
```

---

## `config.py` — All Configuration in One Place

```python
import os
from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────────
ROOT_DIR      = Path("D:/Video Generator")
IMAGES_DIR    = ROOT_DIR / "images"
VIDEOS_DIR    = ROOT_DIR / "videos"
LOGS_DIR      = ROOT_DIR / "logs"
CREDS_FILE    = ROOT_DIR / "credentials.json"
TOKEN_FILE    = ROOT_DIR / "token.json"

# ── Browser ────────────────────────────────────────────────────────────────
CDP_ENDPOINT       = "http://localhost:9222"
DOCS_TAB_PATTERN   = "docs.google.com"
FLOW_TAB_PATTERN   = "labs.google.fx/tools/flow"

# ── Google Docs ────────────────────────────────────────────────────────────
GOOGLE_DOC_ID      = os.getenv("GOOGLE_DOC_ID", "")  # set in .env
DOCS_SCOPES        = ["https://www.googleapis.com/auth/documents.readonly",
                       "https://www.googleapis.com/auth/drive.readonly"]

# ── Google Flow — Required Configuration ───────────────────────────────────
# These match exactly what is visible in IMAGE 2.
# The system will click each button if it is not already active.
REQUIRED_CONFIG = {
    "mode":   "Video",        # Image | Video
    "type":   "Frames",       # Frames | Ingredients
    "aspect": "16:9",         # 9:16 | 16:9
    "count":  "x1",           # x1 | x2 | x3 | x4
    "model":  "Veo 3.1 - Fast"
}

# ── Timeouts (milliseconds) ────────────────────────────────────────────────
PAGE_LOAD_TIMEOUT       = 10_000
UPLOAD_TIMEOUT          = 15_000
GENERATION_TIMEOUT      = 300_000   # 5 minutes — videos can take a while
POLL_INTERVAL           = 5_000     # check every 5 seconds during generation
POST_CLICK_DELAY        = 800       # wait after each UI click

# ── Video Naming ───────────────────────────────────────────────────────────
VIDEO_NAME_TEMPLATE = "row_{row_num:03d}_{timestamp}.mp4"
```

---

## `modules/browser.py` — CDP Attachment

```python
"""
Attaches Playwright to the already-running Brave browser via CDP.
Brave MUST have been launched with:
  --remote-debugging-port=9222 --user-data-dir="C:\BraveDebug"

Create a Windows shortcut or batch file with that command and use it
every time you open Brave for this automation. The user-data-dir keeps
the debug profile separate from your normal Brave profile.
"""

from playwright.sync_api import sync_playwright, BrowserContext, Page
from config import CDP_ENDPOINT
import logging

log = logging.getLogger(__name__)

def attach_to_brave() -> tuple:
    """Returns (playwright_instance, browser, context)."""
    p = sync_playwright().start()
    try:
        browser = p.chromium.connect_over_cdp(CDP_ENDPOINT)
        log.info(f"Attached to Brave via CDP at {CDP_ENDPOINT}")
    except Exception as e:
        raise RuntimeError(
            f"Could not connect to Brave at {CDP_ENDPOINT}.\n"
            f"Make sure Brave is running with --remote-debugging-port=9222.\n"
            f"Original error: {e}"
        )
    context = browser.contexts[0]
    return p, browser, context


def find_tab(context: BrowserContext, url_pattern: str) -> Page:
    """Finds an open tab whose URL contains url_pattern."""
    for page in context.pages:
        if url_pattern in page.url:
            log.info(f"Found tab: {page.url}")
            return page
    raise RuntimeError(
        f"No open tab found matching '{url_pattern}'.\n"
        f"Open tabs are: {[p.url for p in context.pages]}"
    )
```

---

## `modules/docs_extractor.py` — Google Docs Parsing

```python
"""
Uses the Google Docs REST API to extract the table from the shared doc.

Refer to IMAGE 1 to understand the table structure:
  - Column 0: row number (skip)
  - Column 1: image cell — contains 2 inline images (start frame, end frame)
  - Column 2: prompt cell — contains the full prompt text

Google Docs stores inline images as references to inlineObjects.
The actual image URLs are in document['inlineObjects'][id]['inlineObjectProperties']
['embeddedObject']['imageProperties']['sourceUri']  (or contentUri for Drive-hosted).
"""

import os, requests, logging
from pathlib import Path
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from config import CREDS_FILE, TOKEN_FILE, DOCS_SCOPES, IMAGES_DIR

log = logging.getLogger(__name__)


def get_credentials() -> Credentials:
    """OAuth2 flow — opens browser on first run, uses cached token after."""
    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), DOCS_SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(CREDS_FILE), DOCS_SCOPES)
            creds = flow.run_local_server(port=0)
        TOKEN_FILE.write_text(creds.to_json())
    return creds


def get_document(doc_id: str, creds: Credentials) -> dict:
    service = build('docs', 'v1', credentials=creds)
    return service.documents().get(documentId=doc_id).execute()


def extract_inline_image_ids(cell: dict) -> list[str]:
    """Walk a table cell's content and collect all inlineObjectElement IDs."""
    ids = []
    for content in cell.get('content', []):
        for elem in content.get('paragraph', {}).get('elements', []):
            inline_id = elem.get('inlineObjectElement', {}).get('inlineObjectId')
            if inline_id:
                ids.append(inline_id)
    return ids


def extract_text(cell: dict) -> str:
    """Extract all text from a table cell, preserving newlines."""
    parts = []
    for content in cell.get('content', []):
        for elem in content.get('paragraph', {}).get('elements', []):
            text = elem.get('textRun', {}).get('content', '')
            parts.append(text)
    return ''.join(parts).strip()


def get_image_url(doc: dict, inline_id: str) -> str:
    """Resolve an inlineObjectId to a downloadable image URL."""
    obj = doc['inlineObjects'][inline_id]
    props = obj['inlineObjectProperties']['embeddedObject']
    # Try sourceUri first (externally hosted), fall back to contentUri (Drive-hosted)
    return props.get('imageProperties', {}).get('sourceUri') or \
           props.get('imageProperties', {}).get('contentUri', '')


def download_image(url: str, save_path: Path, creds: Credentials) -> Path:
    """Download an image from Google's CDN. Uses OAuth token for Drive-hosted images."""
    headers = {"Authorization": f"Bearer {creds.token}"}
    r = requests.get(url, headers=headers, stream=True, timeout=30)
    r.raise_for_status()
    save_path.parent.mkdir(parents=True, exist_ok=True)
    with open(save_path, 'wb') as f:
        for chunk in r.iter_content(chunk_size=8192):
            f.write(chunk)
    log.info(f"Downloaded image → {save_path}")
    return save_path


def extract_rows(doc_id: str) -> list[dict]:
    """
    Main extraction function. Returns list of dicts:
      {
        'row_num': int,
        'prompt': str,
        'local_images': [Path, Path]   # [start_frame, end_frame]
      }
    """
    creds = get_credentials()
    doc   = get_document(doc_id, creds)

    rows = []
    for body_elem in doc['body']['content']:
        if 'table' not in body_elem:
            continue

        table = body_elem['table']
        for row_idx, row in enumerate(table['tableRows']):
            if row_idx == 0:
                continue  # skip header — see IMAGE 1

            cells = row['tableCells']
            row_num = row_idx  # 1-based after skip

            # Column 1: images (see IMAGE 1 — two inline images per cell)
            image_ids = extract_inline_image_ids(cells[1])
            if len(image_ids) < 2:
                log.warning(f"Row {row_num}: expected 2 images, found {len(image_ids)}. Skipping.")
                continue

            # Column 2: prompt text
            prompt = extract_text(cells[2])
            if not prompt:
                log.warning(f"Row {row_num}: empty prompt. Skipping.")
                continue

            # Download both images
            local_images = []
            for frame_idx, img_id in enumerate(image_ids[:2]):
                img_url  = get_image_url(doc, img_id)
                frame_name = "start" if frame_idx == 0 else "end"
                save_path  = IMAGES_DIR / f"row{row_num:03d}_{frame_name}.png"
                local_images.append(download_image(img_url, save_path, creds))

            rows.append({
                'row_num':      row_num,
                'prompt':       prompt,
                'local_images': local_images  # [start_frame_path, end_frame_path]
            })
            log.info(f"Extracted row {row_num}: {len(prompt)} chars prompt, 2 images")

    log.info(f"Total rows extracted: {len(rows)}")
    return rows
```

---

## `modules/flow_controller.py` — Google Flow UI Automation

```python
"""
All interaction with the Google Flow UI.

ALWAYS refer to the attached images when working on selectors:
  - IMAGE 2: Shows the config panel — button labels, dropdown, layout.
  - IMAGE 3: Shows the Frames upload zones (Start / End). 
             USE THIS IMAGE to find the correct selectors for file upload.
  - IMAGE 4: Shows the download button after generation.
             USE THIS IMAGE to know what to wait for and what to click.

SELECTOR STRATEGY:
  Prefer in this order:
    1. aria-label or role attributes  (most stable)
    2. Visible text content           (stable if UI language doesn't change)
    3. data-* attributes              (stable if present)
    4. CSS classes                    (last resort — change with UI updates)
  
  Never hardcode pixel coordinates. Always use locators.
"""

from playwright.sync_api import Page
from pathlib import Path
from config import REQUIRED_CONFIG, POST_CLICK_DELAY, GENERATION_TIMEOUT, POLL_INTERVAL
import logging, time

log = logging.getLogger(__name__)


# ── Configuration Verification ─────────────────────────────────────────────

def is_button_active(page: Page, label: str) -> bool:
    """
    Check if a toggle/mode button is currently selected.
    Google Flow buttons use aria-pressed or an active CSS class.
    Inspect the actual DOM (F12) to confirm which attribute is used.
    """
    btn = page.locator(f'button:has-text("{label}")').first
    aria = btn.get_attribute('aria-pressed')
    if aria is not None:
        return aria == 'true'
    classes = btn.get_attribute('class') or ''
    return 'active' in classes or 'selected' in classes


def click_if_inactive(page: Page, label: str):
    """Click a button only if it is not already active."""
    if not is_button_active(page, label):
        log.info(f"Activating button: {label}")
        page.locator(f'button:has-text("{label}")').first.click()
        page.wait_for_timeout(POST_CLICK_DELAY)
    else:
        log.info(f"Button already active: {label}")


def verify_and_apply_config(page: Page):
    """
    Checks each setting from REQUIRED_CONFIG (see IMAGE 2) and applies
    corrections if any setting is wrong.

    Settings to verify (in order):
      1. Video mode button
      2. Frames type button  ← when this is clicked, Start/End upload zones appear
      3. 16:9 aspect ratio button
      4. x1 count button
      5. Model dropdown = Veo 3.1 - Fast
    """
    log.info("Verifying Google Flow configuration...")

    click_if_inactive(page, REQUIRED_CONFIG['mode'])    # "Video"
    click_if_inactive(page, REQUIRED_CONFIG['type'])    # "Frames"
    click_if_inactive(page, REQUIRED_CONFIG['aspect'])  # "16:9"
    click_if_inactive(page, REQUIRED_CONFIG['count'])   # "x1"

    # Verify model dropdown
    # Adjust selector after inspecting the actual DOM (see IMAGE 2 — model dropdown)
    dropdown = page.locator('[role="combobox"], select, [aria-haspopup="listbox"]').first
    current_model = dropdown.inner_text().strip()
    if REQUIRED_CONFIG['model'] not in current_model:
        log.info(f"Changing model from '{current_model}' to '{REQUIRED_CONFIG['model']}'")
        dropdown.click()
        page.wait_for_timeout(POST_CLICK_DELAY)
        page.locator(f'[role="option"]:has-text("{REQUIRED_CONFIG["model"]}")').click()
        page.wait_for_timeout(POST_CLICK_DELAY)

    log.info("Configuration verified and applied.")


# ── Frame Upload ───────────────────────────────────────────────────────────

def upload_frame(page: Page, frame_label: str, image_path: Path):
    """
    Upload one frame image to the Start or End upload zone.

    Refer to IMAGE 3 to understand the layout:
      - frame_label is either "Start" or "End"
      - Each zone has a clickable area that triggers a hidden file input
    
    Implementation note:
      Google Flow likely uses a hidden <input type="file"> behind a styled div.
      Two approaches (try #1 first):
        Approach 1: Click the zone, then intercept the file chooser dialog.
        Approach 2: Directly call set_input_files() on the hidden input element,
                    after removing the 'display:none' style if needed.
    """
    log.info(f"Uploading {frame_label} frame: {image_path}")

    # Approach 1 — intercept file chooser (preferred)
    # The zone button text matches "Start" or "End" from IMAGE 3
    zone_locator = page.locator(f'[aria-label*="{frame_label}" i], button:has-text("{frame_label}")').first
    with page.expect_file_chooser() as fc_info:
        zone_locator.click()
    file_chooser = fc_info.value
    file_chooser.set_files(str(image_path))
    page.wait_for_timeout(POST_CLICK_DELAY)
    log.info(f"{frame_label} frame uploaded.")


# ── Prompt Input & Submission ──────────────────────────────────────────────

def paste_prompt_and_submit(page: Page, prompt: str):
    """
    Clears any existing text, types the full prompt, then presses Enter.

    Refer to IMAGE 2 / IMAGE 5:
      - The prompt box is at the bottom of the interface
      - It reads "What do you want to create?" when empty
      - Pressing Enter (or clicking the arrow button) submits
    """
    log.info(f"Pasting prompt ({len(prompt)} chars)...")

    # Locate prompt textarea — adjust selector after DOM inspection
    prompt_box = page.locator(
        'textarea[placeholder*="create" i], '
        '[contenteditable="true"], '
        'input[placeholder*="create" i]'
    ).first

    prompt_box.click()
    # Select all existing text and replace (more reliable than .clear() + .type())
    prompt_box.press("Control+a")
    prompt_box.fill(prompt)
    page.wait_for_timeout(500)

    log.info("Prompt pasted. Pressing Enter to submit...")
    prompt_box.press("Enter")


# ── Wait for Generation & Download ────────────────────────────────────────

def wait_for_video_and_download(page: Page, save_path: Path):
    """
    Polls the page until a download button appears (see IMAGE 4).
    Then triggers the download and saves to save_path.

    Refer to IMAGE 4 to identify:
      - The exact text/icon of the Download button
      - Any progress indicator shown during generation (to confirm submission worked)
    """
    log.info("Waiting for video generation to complete...")
    log.info(f"  Timeout: {GENERATION_TIMEOUT / 1000}s | Poll every: {POLL_INTERVAL / 1000}s")

    # Wait for a loading/progress indicator to appear first
    # (confirms the generation started — adjust selector from IMAGE 4)
    try:
        page.locator('[aria-label*="generating" i], [class*="progress"], [class*="loading"]') \
            .wait_for(timeout=15_000)
        log.info("Generation started (progress indicator detected).")
    except:
        log.warning("Could not detect progress indicator. Generation may have started anyway.")

    # Now wait for the download button (see IMAGE 4 for exact button text/icon)
    download_btn = page.locator(
        'button:has-text("Download"), '
        'a[download], '
        '[aria-label*="download" i]'
    ).first

    download_btn.wait_for(state='visible', timeout=GENERATION_TIMEOUT)
    log.info("Video ready. Initiating download...")

    save_path.parent.mkdir(parents=True, exist_ok=True)
    with page.expect_download(timeout=60_000) as dl_info:
        download_btn.click()
    download = dl_info.value
    download.save_as(str(save_path))
    log.info(f"Video saved → {save_path}")


# ── Full Row Pipeline ──────────────────────────────────────────────────────

def process_row(page: Page, row: dict):
    """
    Processes a single table row from Google Docs (see IMAGE 1):
      row['local_images'][0] → Start frame (first image in docs cell)
      row['local_images'][1] → End frame   (second image in docs cell)
      row['prompt']          → Full prompt text from docs cell

    Steps:
      1. Upload start frame to Start zone  (see IMAGE 3)
      2. Upload end frame to End zone      (see IMAGE 3)
      3. Paste prompt and submit           (see IMAGE 2 / IMAGE 5)
      4. Wait for video, download          (see IMAGE 4)
    """
    from config import VIDEOS_DIR, VIDEO_NAME_TEMPLATE
    from datetime import datetime

    log.info(f"=== Processing row {row['row_num']} ===")

    upload_frame(page, "Start", row['local_images'][0])
    upload_frame(page, "End",   row['local_images'][1])
    paste_prompt_and_submit(page, row['prompt'])

    timestamp  = datetime.now().strftime("%Y%m%d_%H%M%S")
    video_name = VIDEO_NAME_TEMPLATE.format(row_num=row['row_num'], timestamp=timestamp)
    save_path  = VIDEOS_DIR / video_name

    wait_for_video_and_download(page, save_path)
    return save_path
```

---

## `modules/downloader.py` — Download Utilities

```python
"""
Handles video saving and output path management.
Videos are saved to D:\Video Generator\videos\ as configured in config.py.
"""

from pathlib import Path
import shutil, logging

log = logging.getLogger(__name__)


def ensure_output_dirs():
    from config import IMAGES_DIR, VIDEOS_DIR, LOGS_DIR
    for d in [IMAGES_DIR, VIDEOS_DIR, LOGS_DIR]:
        d.mkdir(parents=True, exist_ok=True)
        log.info(f"Ensured directory: {d}")


def save_failed_row(row: dict, error: str):
    """Append a failed row to logs/failed_rows.json for selective rerun."""
    import json
    from config import LOGS_DIR
    failed_file = LOGS_DIR / "failed_rows.json"
    existing = []
    if failed_file.exists():
        existing = json.loads(failed_file.read_text())
    existing.append({
        'row_num': row.get('row_num'),
        'prompt_preview': row.get('prompt', '')[:100],
        'error': error
    })
    failed_file.write_text(json.dumps(existing, indent=2))
    log.error(f"Row {row.get('row_num')} failed: {error}")
```

---

## `main.py` — Orchestrator

```python
"""
Entry point. Run this to execute the full automation.

Usage:
  python main.py

Requirements:
  - Brave browser must be running with --remote-debugging-port=9222
  - Google Docs tab must be open and you must be logged into Google
  - Google Flow tab must be open at labs.google.fx/tools/flow
  - .env file must contain GOOGLE_DOC_ID=<your doc id>
"""

import logging, sys
from dotenv import load_dotenv
from config import DOCS_TAB_PATTERN, FLOW_TAB_PATTERN, GOOGLE_DOC_ID

load_dotenv()
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('logs/run.log')
    ]
)
log = logging.getLogger(__name__)

from modules.browser      import attach_to_brave, find_tab
from modules.docs_extractor import extract_rows
from modules.flow_controller import verify_and_apply_config, process_row
from modules.downloader   import ensure_output_dirs, save_failed_row


def main():
    ensure_output_dirs()

    # ── Phase 1: Connect to Brave ──────────────────────────────────────────
    log.info("Attaching to Brave browser...")
    p, browser, context = attach_to_brave()

    try:
        # ── Phase 2: Extract all rows from Google Docs ─────────────────────
        # Refer to IMAGE 1 for the table structure being parsed.
        log.info("Extracting rows from Google Docs...")
        docs_page = find_tab(context, DOCS_TAB_PATTERN)
        rows = extract_rows(GOOGLE_DOC_ID)
        log.info(f"Found {len(rows)} rows to process.")

        if not rows:
            log.warning("No rows found. Check the doc ID and table structure (see IMAGE 1).")
            return

        # ── Phase 3: Verify Google Flow config ─────────────────────────────
        # Refer to IMAGE 2 for the required configuration state.
        log.info("Switching to Google Flow tab...")
        flow_page = find_tab(context, FLOW_TAB_PATTERN)
        flow_page.bring_to_front()
        verify_and_apply_config(flow_page)

        # ── Phase 4 & 5: Process each row ──────────────────────────────────
        # Refer to IMAGE 3 (upload zones) and IMAGE 4 (download button).
        results = {'success': [], 'failed': []}

        for row in rows:
            try:
                video_path = process_row(flow_page, row)
                results['success'].append({'row': row['row_num'], 'video': str(video_path)})
            except Exception as e:
                save_failed_row(row, str(e))
                results['failed'].append(row['row_num'])
                log.error(f"Row {row['row_num']} failed: {e}. Continuing with next row...")

        # ── Summary ────────────────────────────────────────────────────────
        log.info("=" * 50)
        log.info(f"DONE. {len(results['success'])} succeeded, {len(results['failed'])} failed.")
        if results['failed']:
            log.warning(f"Failed rows: {results['failed']} — check logs/failed_rows.json")

    finally:
        p.stop()


if __name__ == "__main__":
    main()
```

---

## `requirements.txt`

```
playwright==1.44.0
google-api-python-client==2.131.0
google-auth==2.29.0
google-auth-oauthlib==1.2.0
google-auth-httplib2==0.2.0
requests==2.31.0
python-dotenv==1.0.1
```

---

## `.env` Template

```env
GOOGLE_DOC_ID=1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms
```

Replace the value with the actual Document ID from your coworker's Google Docs URL:
`https://docs.google.com/document/d/THIS_PART_IS_THE_ID/edit`

---

## Setup Steps (Run Once)

```bash
# 1. Install dependencies
pip install -r requirements.txt
playwright install chromium

# 2. Set up Google Cloud credentials
#    - Go to console.cloud.google.com
#    - Create project → Enable "Google Docs API" and "Google Drive API"
#    - Create OAuth 2.0 credentials → Download as credentials.json
#    - Place credentials.json in D:\Video Generator\

# 3. Create .env with your doc ID
echo GOOGLE_DOC_ID=your_doc_id_here > .env

# 4. Create Brave debug shortcut — run this BEFORE the automation
"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe" ^
  --remote-debugging-port=9222 ^
  --user-data-dir="C:\BraveDebugProfile"

# 5. In Brave: open Google Docs tab (log into Google) + Google Flow tab (log into Google)

# 6. Run
python main.py
```

---

## Selector Debugging Guide

If any UI interaction fails, use this process before changing any code:

1. Open Brave DevTools (`F12`) on the Google Flow tab
2. Use the element picker to inspect the exact element
3. Check for: `aria-label`, `aria-pressed`, `aria-selected`, `role`, `data-*` attributes
4. Update the relevant locator string in `flow_controller.py`
5. Test with `page.locator('...').first.highlight()` to confirm before clicking

**Common failure points and what to check:**

| Failure | Likely Cause | Fix |
|---|---|---|
| Config buttons not activating | Wrong active state attribute | Inspect aria-pressed vs class |
| File upload not triggering | File chooser not intercepted | Try `set_input_files` on hidden input directly |
| Prompt not submitting | Contenteditable vs textarea | Check element type in DevTools |
| Download not found | Button text changed | Inspect after a real generation |
| Generation timeout | Video took > 5 min | Increase `GENERATION_TIMEOUT` in config.py |

---

## Image Summary — What to Attach

| # | Image | Status | Why It's Needed |
|---|---|---|---|
| 1 | Google Docs table structure | ✅ Already provided | Table column layout, image placement, prompt text |
| 2 | Google Flow config panel | ✅ Already provided | Button labels, dropdown, required active states |
| 3 | Google Flow — Frames upload zones | ❗ Take this screenshot | Start/End upload zone selectors |
| 4 | Google Flow — Post-generation / Download button | ❗ Take this screenshot | Download button selector, progress indicator |
| 5 | Google Flow — Prompt input zoomed | 🟡 Optional | Prompt box selector, submit button |

> Images 1 and 2 are sufficient to begin implementation of Phases 1–3. Images 3 and 4 are **required** before implementing Phase 4 (upload + download). Take them by manually trying one generation on Google Flow and screenshotting at each step.
