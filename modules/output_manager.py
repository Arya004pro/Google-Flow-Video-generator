"""
modules/output_manager.py
â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
Utility functions for output directory management and failure logging.
"""

import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)


def ensure_output_dirs():
    """Create images/, videos/, and logs/ directories if they don't exist."""
    from config import IMAGES_DIR, VIDEOS_DIR, LOGS_DIR

    for d in [IMAGES_DIR, VIDEOS_DIR, LOGS_DIR]:
        d.mkdir(parents=True, exist_ok=True)


def save_failed_row(row: dict, error: str):
    """
    Append a failed-row entry to logs/failed_rows.json.
    Used for selective reruns after a partial failure.
    """
    from config import LOGS_DIR

    failed_file = LOGS_DIR / "failed_rows.json"

    existing = []
    if failed_file.exists():
        try:
            existing = json.loads(failed_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = []

    existing.append(
        {
            "row_num": row.get("row_num"),
            "prompt_preview": row.get("prompt", "")[:120],
            "error": error,
        }
    )
    failed_file.write_text(
        json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    log.error(f"Row {row.get('row_num')} saved to failed_rows.json: {error}")


def print_summary(results: dict):
    """Print a final run summary to the log."""
    ok = results.get("success", [])
    fail = results.get("failed", [])
    log.info("")
    log.info(f"[OK] Completed: {len(ok)} succeeded, {len(fail)} failed")
    if fail:
        log.warning(f"Failed rows: {fail}")
    log.info("")

