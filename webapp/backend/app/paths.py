"""Where the backend keeps its .env file and logs."""

import os
import sys
from pathlib import Path

INSTALLED_APP_ID = "ai.fleet.jellyfin-mcp"


def data_dir() -> Path:
    """Repo root; in the installed app a folder that updates and restarts leave alone."""
    if getattr(sys, "frozen", False):
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / INSTALLED_APP_ID
    return Path(__file__).resolve().parents[3]


def env_file() -> Path:
    return data_dir() / ".env"
