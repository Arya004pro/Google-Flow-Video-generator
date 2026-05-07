import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ── Paths ──────────────────────────────────────────────────────────────────
ROOT_DIR = Path("D:/Video Generator")
IMAGES_DIR = ROOT_DIR / "images"
VIDEOS_DIR = ROOT_DIR / "videos"
LOGS_DIR = ROOT_DIR / "logs"

# ── Browser ────────────────────────────────────────────────────────────────
CDP_ENDPOINT = "http://localhost:9222"
FLOW_HOME_URL = "https://labs.google/fx/tools/flow"

# ── Google Docs ────────────────────────────────────────────────────────────
# Loaded from .env  (GOOGLE_DOC_ID=1b5HMS0o...)
GOOGLE_DOC_ID = os.getenv(
    "GOOGLE_DOC_ID",
    "1b5HMS0ohtFXE2XvCPZBPQbc2-87PzFTXwcqeXGGox3g",  # fallback hard-code
)

# ── Google Flow — Required Configuration ───────────────────────────────────
# Matches exactly what is visible in the config panel (screenshot 2).
REQUIRED_CONFIG = {
    "mode": "Video",  # Video (not Image)
    "type": "Frames",  # Frames (not Ingredients)
    "aspect": "9:16",  # 9:16 portrait
    "count": "x1",  # 1 video per run
    "model": "Veo 3.1 - Fast",  # model dropdown value
}

# Stable selectors confirmed from Flow project DOM (Radix tabs + role attrs).
FLOW_SELECTORS = {
    "video_tab": 'button[id^="radix-"][id$="-trigger-VIDEO"][role="tab"]',
    "frames_tab": 'button[id^="radix-"][id$="-trigger-VIDEO_FRAMES"][role="tab"]',
    "landscape_tab": 'button[id^="radix-"][id$="-trigger-LANDSCAPE"][role="tab"]',
    "portrait_tab": 'button[id^="radix-"][id$="-trigger-PORTRAIT"][role="tab"]',
    "count_x1_tab": 'button[id^="radix-"][id$="-trigger-1"][role="tab"]',
    "prompt_box": 'div[role="textbox"][contenteditable="true"]',
}

# ── Timeouts (milliseconds) ────────────────────────────────────────────────
PAGE_LOAD_TIMEOUT = 20_000
UPLOAD_TIMEOUT = 30_000
IMAGE_RENDER_TIMEOUT = 120_000  # wait up to 2 min for image to hit 100 %
GENERATION_TIMEOUT = 600_000  # wait up to 10 min for video generation
POLL_INTERVAL = 5_000
POST_CLICK_DELAY = 1_200  # ms to wait after each UI click

# ── Video Naming ───────────────────────────────────────────────────────────
VIDEO_NAME_TEMPLATE = "row_{row_num:03d}_{timestamp}.mp4"
