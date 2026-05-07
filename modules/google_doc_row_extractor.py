"""
modules/google_doc_row_extractor.py
â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
Extracts the table from the Google Doc WITHOUT using the Google Cloud API.

Strategy (no credentials needed):
  Uses Playwright page.evaluate() to call fetch() from WITHIN the browser
  that is already logged into Google. This avoids the 401 that occurs when
  using requests + extracted cookies externally.

  Steps:
    1. Navigate the temp page to docs.google.com (right origin)
    2. Call fetch(exportUrl) inside the browser -> authenticated HTML
    3. Parse HTML with BeautifulSoup
    4. Download images via browser fetch -> base64 -> save locally

Table structure (confirmed from screenshot):
   Column 0 -> NUMBER
   Column 1 -> START FRAME  (one image)
   Column 2 -> END FRAME    (one image)
   Column 3 -> PROMPT       (long text block)

Also handles the 3-column variant (NUMBER | BOTH IMAGES | PROMPT) as fallback.
"""

import base64
import logging
from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import BrowserContext, Page

from config import GOOGLE_DOC_ID, IMAGES_DIR

log = logging.getLogger(__name__)


def _infer_image_extension(url: str) -> str:
    """Infer image extension from data URI header or URL path."""
    lower = (url or "").lower()

    if lower.startswith("data:image/"):
        mime_part = lower.split(";", 1)[0]  # e.g. data:image/webp
        subtype = mime_part.replace("data:image/", "").strip()
        if subtype in ("jpeg", "jpg"):
            return "jpg"
        if subtype in ("png", "webp", "gif", "bmp", "avif"):
            return subtype
        return "jpg"

    path_part = lower.split("?", 1)[0]
    for ext in ("webp", "png", "jpg", "jpeg", "gif", "bmp", "avif"):
        if path_part.endswith(f".{ext}"):
            return "jpg" if ext == "jpeg" else ext

    return "jpg"


def _detect_image_extension_from_bytes(raw: bytes, fallback_ext: str = "jpg") -> str:
    """Detect extension using file signatures to handle mislabeled URLs/data URIs."""
    if len(raw) >= 12 and raw[:3] == b"\xff\xd8\xff":
        return "jpg"
    if len(raw) >= 8 and raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp"
    if len(raw) >= 6 and raw[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if len(raw) >= 2 and raw[:2] == b"BM":
        return "bmp"
    if len(raw) >= 12 and raw[4:12] in (b"ftypavif", b"ftypavis"):
        return "avif"
    return fallback_ext or "jpg"


# â”€â”€ Browser-based authenticated fetch â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


def _browser_fetch_text(page: Page, url: str) -> str:
    """
    Fetch a URL as text using the browser's own session (already logged into Google).
    Avoids the 401 that occurs when using requests + extracted cookies externally.
    """
    log.info(f"   Browser-fetching: {url[:90]}...")
    result = page.evaluate(
        """async (url) => {
            const resp = await fetch(url, {
                credentials: 'include',
                headers: { 'Accept': 'text/html,*/*' }
            });
            if (!resp.ok) {
                throw new Error('HTTP ' + resp.status + ' fetching ' + url);
            }
            return await resp.text();
        }""",
        url,
    )
    log.info(f"   Fetched {len(result):,} characters.")
    return result


def _browser_fetch_base64(page: Page, url: str) -> bytes:
    """
    Fetch a binary resource (image) via the browser and return raw bytes.
    Uses ArrayBuffer -> base64 -> Python bytes pipeline.
    """
    b64: str = page.evaluate(
        """async (url) => {
            const resp = await fetch(url, { credentials: 'include' });
            if (!resp.ok) {
                throw new Error('HTTP ' + resp.status + ' fetching ' + url);
            }
            const buf   = await resp.arrayBuffer();
            const bytes = new Uint8Array(buf);
            let binary  = '';
            for (let i = 0; i < bytes.byteLength; i++) {
                binary += String.fromCharCode(bytes[i]);
            }
            return btoa(binary);
        }""",
        url,
    )
    return base64.b64decode(b64)


# â”€â”€ Google Doc HTML export â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


def _fetch_doc_html(page: Page, doc_id: str) -> str:
    """
    Fetch the Google Doc as HTML using the browser's authenticated session.
    Navigates to docs.google.com first to be in the right origin for fetch().
    """
    if "google.com" not in page.url:
        page.goto(
            "https://docs.google.com", wait_until="domcontentloaded", timeout=20_000
        )
        page.wait_for_timeout(1_500)

    export_url = f"https://docs.google.com/document/d/{doc_id}/export?format=html"
    html = _browser_fetch_text(page, export_url)
    return html


# â”€â”€ Image downloading â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


def _download_image(page: Page, url: str, save_path: Path) -> Path:
    """Download one image via the browser's authenticated session.
    Handles both:
      - data:image/jpeg;base64,... URIs (embedded in HTML export)
      - Regular https:// URLs (external CDN images)
    """
    if not url:
        raise ValueError("Empty image URL.")

    save_path.parent.mkdir(parents=True, exist_ok=True)

    fallback_ext = save_path.suffix.lstrip(".") or _infer_image_extension(url)

    if url.startswith("data:"):
        # Embedded base64 data URI -- decode directly, no fetch needed
        # Format: data:image/jpeg;base64,<base64data>
        header, b64_data = url.split(",", 1)
        raw = base64.b64decode(b64_data)
    else:
        # External URL -- fetch via browser auth
        raw = _browser_fetch_base64(page, url)

    detected_ext = _detect_image_extension_from_bytes(raw, fallback_ext=fallback_ext)
    final_path = save_path.with_suffix(f".{detected_ext}")

    final_path.write_bytes(raw)
    return final_path


# â”€â”€ HTML table parsing â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


def _parse_and_download(html: str, page: Page) -> list[dict]:
    """
    Parse the exported HTML, extract table rows, download images via browser.
    Returns list of dicts: {row_num, prompt, local_images: [start_path, end_path]}
    """
    soup = BeautifulSoup(html, "lxml")

    tables = soup.find_all("table")
    if not tables:
        raise RuntimeError(
            "No <table> found in the Google Doc HTML export.\n"
            "Make sure the document contains a table with "
            "NUMBER / START FRAME / END FRAME / PROMPT columns."
        )

    table = tables[0]
    all_rows = table.find_all("tr")
    log.info(f"   Table found: {len(all_rows)} rows (including header).")

    rows = []
    for row_idx, tr in enumerate(all_rows):
        cells = tr.find_all(["td", "th"])

        # Skip header row or empty rows
        if row_idx == 0 or not cells:
            continue

        # Debug: log what images are in each cell
        cell_img_counts = [len(c.find_all("img")) for c in cells]
        log.info(
            f"   Row {row_idx}: {len(cells)} cells, imgs per cell: {cell_img_counts}"
        )

        # â”€â”€ Detect column layout â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        if len(cells) >= 4:
            # 4-column: NUMBER | START FRAME | END FRAME | PROMPT
            start_cell = cells[1]
            end_cell = cells[2]
            prompt_cell = cells[3]

            start_imgs = start_cell.find_all("img")
            end_imgs = end_cell.find_all("img")

            # Fallback: try anchor tags if no <img> found
            if not start_imgs:
                start_imgs = [
                    tag
                    for tag in start_cell.find_all("a")
                    if tag.get("href", "").startswith("http")
                ]
            if not end_imgs:
                end_imgs = [
                    tag
                    for tag in end_cell.find_all("a")
                    if tag.get("href", "").startswith("http")
                ]

            if not start_imgs or not end_imgs:
                log.warning(f"Row {row_idx}: Missing images in 4-col layout. Skipping.")
                continue

            start_img_url = start_imgs[0].get("src") or start_imgs[0].get("href") or ""
            end_img_url = end_imgs[0].get("src") or end_imgs[0].get("href") or ""

        elif len(cells) >= 3:
            # 3-column fallback: NUMBER | IMAGES (two) | PROMPT
            img_cell = cells[1]
            prompt_cell = cells[2]
            imgs = img_cell.find_all("img")

            if len(imgs) < 2:
                log.warning(
                    f"Row {row_idx}: Expected 2 images in 3-col layout, "
                    f"found {len(imgs)}. Skipping."
                )
                continue

            start_img_url = imgs[0].get("src", "")
            end_img_url = imgs[1].get("src", "")

        else:
            log.warning(f"Row {row_idx}: Only {len(cells)} cells -- skipping.")
            continue

        # â”€â”€ Extract prompt text â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        prompt = prompt_cell.get_text(separator="\n").strip()
        if not prompt:
            log.warning(f"Row {row_idx}: Empty prompt. Skipping.")
            continue

        log.info(f"   Row {row_idx} start_url: {start_img_url[:70]}")
        log.info(f"   Row {row_idx} end_url:   {end_img_url[:70]}")

        # â”€â”€ Download images via browser â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        IMAGES_DIR.mkdir(parents=True, exist_ok=True)
        start_ext = _infer_image_extension(start_img_url)
        end_ext = _infer_image_extension(end_img_url)
        start_path = IMAGES_DIR / f"row{row_idx:03d}_start.{start_ext}"
        end_path = IMAGES_DIR / f"row{row_idx:03d}_end.{end_ext}"

        try:
            start_path = _download_image(page, start_img_url, start_path)
            end_path = _download_image(page, end_img_url, end_path)
        except Exception as e:
            log.error(f"Row {row_idx}: Image download failed -- {e}")
            continue

        rows.append(
            {
                "row_num": row_idx,
                "prompt": prompt,
                "local_images": [start_path, end_path],
            }
        )

    return rows


# â”€â”€ Public API â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


def extract_rows(context: BrowserContext) -> list[dict]:
    """
    Main entry point.
    Opens a temp page in the existing Brave context (already logged into Google),
    fetches the doc via the browser's own credentials, parses it and
    downloads images, then closes the temp page.
    """
    temp_page = context.new_page()
    try:
        html = _fetch_doc_html(temp_page, GOOGLE_DOC_ID)
        rows = _parse_and_download(html, temp_page)
    finally:
        temp_page.close()
    return rows

