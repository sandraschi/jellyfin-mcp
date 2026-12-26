"""Entry point of the Claude Desktop bundle: MCP over stdio."""

import _strptime  # noqa: F401
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from jellyfin_mcp.server import main

if __name__ == "__main__":
    main()
