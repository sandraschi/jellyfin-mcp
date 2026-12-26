# Build log

## 0.1.1 - 2026-12-26

The first installer would not start on a clean Windows: the window needed VCRUNTIME140.dll (fleet BUG-139).
Fixed with `native/.cargo/config.toml`; `build.ps1` checks the exe.

Built with `native/build.ps1` (installer) and `scripts/mcpb-pack.ps1` (Claude Desktop bundle).

| Problem | Fix |
|---------|-----|
| The packaged backend was only the MCP server: `/health` worked, but none of the `/api` routes the window calls existed | `run_server.py --http` serves the web backend (`webapp/backend/app`) in the packaged exe, with MCP at `/mcp` |
| `next.config.js` had no static export, so `webapp/frontend/out` was never written | Export is on when `NEXT_PUBLIC_API_BASE` is set; `build.ps1` sets it |
| Shell, webapp and test config used the dev port 10934 | Own port 11334 in `backend.rs`; `build.ps1` reads it from there, bakes it into the webapp and compares the test config |
| `build.ps1` tested the undefined `$envSrc`, so the installer got an empty `.env.example`; a stray `} -ForegroundColor Green` followed | `.env.example` is copied, a missing file stops the build |
| `build.ps1` used `uv run pyinstaller`, but PyInstaller was not a dependency | PyInstaller is in the dev group and is started from the project venv |
| `build.ps1` rewrote a file of the installed fastmcp package. With uv's hard links that also changes the shared uv cache | Removed; the package metadata is in the packaged backend, so it is not needed |
| The bundle did not declare `openai`, so it ended at the first import in a clean folder | `fastmcp[openai]` in `mcpb/pyproject.toml` |
| The bundle's `run_server.py` started the server on import, so the pack check failed | Starts only when run as a program |
| No check of the packaged backend | Free port, `/health`, `/api/help/tools` and MCP must answer, `taskkill /F /T` afterwards |
| The shell started the backend with a visible terminal and dropped its output | `CREATE_NO_WINDOW`, output goes to `backend-spawn.log` |
| `biome ci` reported 151 errors | Fixed: real types for `any`, button types, labels, keys, formatting |
| The installer test needs `/api/v1/request-log` | Added |

The test in `webapp/frontend/e2e` stops whatever uses port 10934. Do not run it next to a dev server you need.
