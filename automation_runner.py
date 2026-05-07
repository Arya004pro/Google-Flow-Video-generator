"""
automation_runner.py â€” Entry point
â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
Orchestrates the full automation pipeline:

  Phase 1: Attach to Brave via CDP (must be launched with launch_brave_debug.bat)
  Phase 2: Extract rows from Google Doc (no Google API â€” uses browser cookies)
  Phase 3: For each row â†’ new Flow project â†’ upload frames â†’ prompt â†’ download 1080p

Usage:
  python automation_runner.py

Pre-conditions:
  â€¢ Brave is running via  launch_brave_debug.bat  (port 9222)
  â€¢ You are logged into Google in Brave
  â€¢ Google Doc is accessible to your Google account
"""

import logging
import argparse
import sys
from dotenv import load_dotenv

# â”€â”€ Load .env before anything else â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
load_dotenv()

# â”€â”€ Logging setup â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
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

# â”€â”€ Imports (after logging setup) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
from modules.brave_browser_cdp import attach_to_brave, open_fresh_page
from modules.google_doc_row_extractor import extract_rows
from modules.google_flow_automation import process_row
from modules.output_manager import ensure_output_dirs, save_failed_row, print_summary


# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def run_automation(start_row: int = 1, end_row: int | None = None) -> dict:
    if start_row < 1:
        raise ValueError("start_row must be >= 1")
    if end_row is not None and end_row < start_row:
        raise ValueError("end_row must be >= start_row")

    log.info("Starting automation...")

    ensure_output_dirs()

    # â”€â”€ Phase 1: Connect to Brave â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    log.info("Attaching to Brave browser...")
    p, browser, context = attach_to_brave()

    try:
        # â”€â”€ Phase 2: Extract rows from Google Docs â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        log.info("Extracting rows from Google Doc...")
        rows = extract_rows(context)

        if not rows:
            log.error(
                "No rows found in the Google Doc.\n"
                "Check that the document has the correct table structure:\n"
                "  NUMBER | START FRAME | END FRAME | PROMPT"
            )
            return {"success": [], "failed": []}

        total_rows = len(rows)
        log.info(f"Found {total_rows} rows in Google Doc")

        # Validate and adjust end_row if it exceeds available rows
        if end_row is not None and end_row > total_rows:
            log.info(
                f"End row {end_row} exceeds available rows ({total_rows}). Will stop at row {total_rows}."
            )
            end_row = total_rows

        rows = [
            r
            for r in rows
            if r["row_num"] >= start_row
            and (end_row is None or r["row_num"] <= end_row)
        ]

        if not rows:
            log.warning("No rows matched the requested row range.")
            return {"success": [], "failed": []}

        log.info(
            f"Processing {len(rows)} rows (rows {start_row}-{end_row or total_rows})"
        )

        # â”€â”€ Phase 3: Process each row with Google Flow â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        log.info("Opening Google Flow...")
        flow_page = open_fresh_page(context)

        results = {"success": [], "failed": []}

        for row in rows:
            try:
                video_path = process_row(flow_page, row)
                results["success"].append(
                    {
                        "row": row["row_num"],
                        "video": str(video_path),
                    }
                )
                log.info(f"âœ… Row {row['row_num']}: Video saved")
            except Exception as e:
                log.error(f"âŒ Row {row['row_num']}: {str(e)[:100]}")
                save_failed_row(row, str(e))
                results["failed"].append(row["row_num"])

        # â”€â”€ Summary â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        print_summary(results)
        return results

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


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Google Flow video automation runner")
    parser.add_argument(
        "--start-row", type=int, default=1, help="First row number to process"
    )
    parser.add_argument(
        "--end-row", type=int, default=None, help="Last row number to process"
    )
    return parser.parse_args()


def main():
    args = _parse_args()
    run_automation(start_row=args.start_row, end_row=args.end_row)


if __name__ == "__main__":
    main()

