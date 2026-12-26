"""Entry point for PyInstaller-bundled server.

With --http it serves the web API that the desktop window uses, and MCP at /mcp.
Without it, it is a plain MCP server on stdio.
"""

import _strptime  # noqa: F401
import argparse
import os
import sys

sys.path.insert(0, ".")


def serve_desktop() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--http", action="store_true")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=10934)
    args = parser.parse_args()

    # Without this the MCP package silences logging while it is imported, because its
    # output is not a terminal. Only stdio needs that.
    os.environ.setdefault("JELLYFIN_ALLOW_LOGGING", "1")

    import uvicorn
    from app.main import app

    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


def main() -> None:
    if getattr(sys, "frozen", False):
        from app.paths import env_file
        from dotenv import load_dotenv

        load_dotenv(env_file())  # saved by the Settings page
        if "--http" in sys.argv:
            serve_desktop()
            return

    from jellyfin_mcp.server import main as mcp_main

    mcp_main()


if __name__ == "__main__":
    main()
