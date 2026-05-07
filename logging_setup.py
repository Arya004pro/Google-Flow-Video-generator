"""Shared logging bootstrap for CLI and API entrypoints."""

import io
import logging
import sys

from config import LOGS_DIR

_CONFIGURED = False


def configure_logging() -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return

    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    utf8_stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(utf8_stdout),
            logging.FileHandler(str(LOGS_DIR / "run.log"), encoding="utf-8"),
        ],
    )
    # Silence Flask access-log spam (e.g., repeated /api/status polling).
    logging.getLogger("werkzeug").setLevel(logging.WARNING)

    _CONFIGURED = True
