"""
automation_runner.py - Entry point
Orchestrates the full automation pipeline.
"""

import argparse
import logging

from dotenv import load_dotenv

from logging_setup import configure_logging
from modules.brave_browser_cdp import attach_to_brave, open_fresh_page
from modules.google_doc_row_extractor import extract_rows
from modules.google_flow_automation import process_row
from modules.output_manager import ensure_output_dirs, print_summary, save_failed_row

# Load environment and initialize shared logging once.
load_dotenv()
configure_logging()

log = logging.getLogger(__name__)


def run_automation(start_row: int = 1, end_row: int | None = None) -> dict:
    if start_row < 1:
        raise ValueError("start_row must be >= 1")
    if end_row is not None and end_row < start_row:
        raise ValueError("end_row must be >= start_row")

    log.info("Starting automation...")
    ensure_output_dirs()

    log.info("Attaching to Brave browser...")
    p, browser, context = attach_to_brave()

    try:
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

        if end_row is not None and end_row > total_rows:
            log.info(
                f"End row {end_row} exceeds available rows ({total_rows}). "
                f"Will stop at row {total_rows}."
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

        log.info(f"Processing {len(rows)} rows (rows {start_row}-{end_row or total_rows})")

        log.info("Opening Google Flow...")
        flow_page = open_fresh_page(context)
        results = {"success": [], "failed": []}

        for row in rows:
            try:
                video_path = process_row(flow_page, row)
                results["success"].append({"row": row["row_num"], "video": str(video_path)})
                log.info(f"Row {row['row_num']}: Video saved")
            except Exception as exc:
                log.error(f"Row {row['row_num']}: {str(exc)[:100]}")
                save_failed_row(row, str(exc))
                results["failed"].append(row["row_num"])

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
    parser.add_argument("--start-row", type=int, default=1, help="First row number to process")
    parser.add_argument("--end-row", type=int, default=None, help="Last row number to process")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    run_automation(start_row=args.start_row, end_row=args.end_row)


if __name__ == "__main__":
    main()
