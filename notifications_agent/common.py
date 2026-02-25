"""
Shared utilities for the Notifications Agent.
"""

import logging
import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SOUND_FILE = PROJECT_ROOT / "sounds" / "No God Please No - The Office - 5sec.mp3"

DEBUG = os.environ.get("NOTIFICATIONS_DEBUG", "").lower() in ("1", "true", "yes")


def setup_logging(name: str | None = None) -> logging.Logger:
    """Configure logging and return a logger for the calling module."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )
    return logging.getLogger(name or __name__)


def play_alert() -> None:
    """Play the alert sound."""
    try:
        if sys.platform == "darwin" and SOUND_FILE.exists():
            subprocess.run(["afplay", str(SOUND_FILE)], check=True, capture_output=True)
        else:
            print("\a", end="", flush=True)
    except Exception:
        print("\a", end="", flush=True)
