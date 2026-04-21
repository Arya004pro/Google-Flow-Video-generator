"""
main.py — Entry point
──────────────────────
Orchestrates the full automation pipeline:

  Phase 1: Attach to Brave via CDP (must be launched with launch_brave_debug.bat)
  Phase 2: Extract rows from Google Doc (no Google API — uses browser cookies)
  Phase 3: For each row → new Flow project → upload frames → prompt → download 1080p

Usage:
  python main.py

Pre-conditions:
  • Brave is running via  launch_brave_debug.bat  (port 9222)
  • You are logged into Google in Brave
  • Google Doc is accessible to your Google account
"""

import logging
import sys
from pathlib import Path
from dotenv import load_dotenv

# ── Load .env before anything else ────────────────────────────────────────
load_dotenv()

# ── Logging setup ──────────────────────────────────────────────────────────
from config import LOGS_DIR
LOGS_DIR.mkdir(parents=True, exist_ok=True)

# Use UTF-8 safe stream for Windows terminals that default to cp1252
import io
utf8_stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(utf8_stdout),
        logging.FileHandler(str(LOGS_DIR / "run.log"), encoding="utf-8"),
    ],
)
log = logging.getLogger(__name__)

# ── Imports (after logging setup) ─────────────────────────────────────────
from modules.browser        import attach_to_brave, open_fresh_page
from modules.docs_extractor import extract_rows
from modules.flow_controller import process_row
from modules.downloader     import ensure_output_dirs, save_failed_row, print_summary


# ──────────────────────────────────────────────────────────────────────────
def main():
    log.info("=" * 60)
    log.info("Google Flow Video Automation — starting")
    log.info("=" * 60)

    ensure_output_dirs()

    # ── Phase 1: Connect to Brave ──────────────────────────────────────
    log.info("\n[Phase 1] Attaching to Brave browser...")
    p, browser, context = attach_to_brave()

    try:
        # ── Phase 2: Extract rows from Google Docs ─────────────────────
        log.info("\n[Phase 2] Extracting rows from Google Doc...")
        rows = extract_rows(context)

        if not rows:
            log.error(
                "No rows found in the Google Doc.\n"
                "Check that the document has the correct table structure:\n"
                "  NUMBER | START FRAME | END FRAME | PROMPT"
            )
            return

        log.info(f"Found {len(rows)} row(s) to process.")
        for r in rows:
            log.info(
                f"  Row {r['row_num']}: "
                f"images={[p.name for p in r['local_images']]}, "
                f"prompt_len={len(r['prompt'])}"
            )

        # ── Phase 3: Process each row with Google Flow ─────────────────
        log.info("\n[Phase 3] Opening Google Flow tab...")
        flow_page = open_fresh_page(context)

        results = {"success": [], "failed": []}

        for row in rows:
            try:
                video_path = process_row(flow_page, row)
                results["success"].append({
                    "row":   row["row_num"],
                    "video": str(video_path),
                })
            except Exception as e:
                log.error(f"Row {row['row_num']} failed: {e}", exc_info=True)
                save_failed_row(row, str(e))
                results["failed"].append(row["row_num"])
                log.info("Continuing with next row...")

        # ── Summary ────────────────────────────────────────────────────
        print_summary(results)

    finally:
        flow_page_ref = None
        try:
            flow_page_ref = flow_page
        except NameError:
            pass
        if flow_page_ref:
            try:
                flow_page_ref.close()
            except Exception:
                pass
        p.stop()
        log.info("Playwright stopped. Done.")


if __name__ == "__main__":
    main()
