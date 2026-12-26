
## [0.1.1] - 2026-12-26

### Added
- REST: `GET /api/v1/request-log` (method, path and status of the last 200 requests), used by the installer test.
- Claude Desktop bundle: asks for the Jellyfin address and API key. Before, there was no way to enter them.
- `INSTALL.md`.

### Fixed
- Requests use the `Authorization: MediaBrowser` header. Jellyfin 12 no longer accepts the old `X-Emby-Token` by default.
  Not tested against a real server.
- The desktop app did not start on a PC without the Microsoft Visual C++ runtime. The runtime is now built in.
- The Claude Desktop bundle did not start on a PC without this repo: the `openai` package was missing in its list.
- The installed app could not show anything: its backend had none of the routes the window calls. It now contains the
  web backend.
- Settings can be saved. The page sent a request the backend does not have and used other field names; the file it
  would have written was never read again. The installed app keeps them in
  `%LOCALAPPDATA%\ai.fleet.jellyfin-mcp\.env`.
- The settings route accepts only the known setting names. It took any name and set it as environment variable.
- AI Chat and creating a user call routes that exist, and the chat offers the models of the LLM server.
- RAG Search shows its results and the sync state.
- `/mcp` of the web backend works and has the tools. It was at the wrong path, not started, and without tools.
- Without an API key, pages say what to do instead of "Failed to load".
- The installed app has its own port, 11334, and opens no terminal window. It used the developer port 10934.
- API keys are not filled into the settings form in shortened form, which would have replaced the real key on save.
- Closing the desktop app left its backend server running, and the next start used that old server, also after
  an update (fleet BUG-136). The app now stops the whole backend on exit, and at startup removes a server that an
  earlier run left behind. Dev servers and services on the port are not touched.
- The desktop app reports when another program holds its port. It used to say "ready" and show the other server.
- The desktop shell did not compile: `backend.rs` had missing imports.
- `jellyfin_agentic` never reached a language model: it called FastMCP with arguments that do not exist, and the
  server's own LLM handler had the wrong signature and return type (fleet BUG-119). `natural_query` and
  `workflow` now work with any OpenAI-compatible endpoint. Tests in `tests/unit/test_agentic.py`.
- The model now looks things up with the read-only tools instead of guessing. `workflow` can also create
  playlists, and nothing else that changes the server.

- The server used `app.state`, which FastMCP does not have: it logged "service initialization failed" at startup
  although it was connected, and raised an error at every shutdown.

### Changed
- `jellyfin_agentic(operation="batch")` returns `NOT_IMPLEMENTED`. It reported success without doing anything.
- New dependency: `fastmcp[openai]`.

## Changes from 2026-12-22 (part of 0.1.1)

### Fixed
- `jellyfin_media`, `jellyfin_server`, `jellyfin_streaming` and `jellyfin_rag` were flagged read-only although they can delete, restart, stop sessions or purge the index. They are now flagged destructive, so MCP clients ask first. Regression test in `tests/unit/test_tool_annotations.py`.

## Changes from 2026-06-14 (part of 0.1.1)

### Added
- Tauri CORS: 	auri://localhost, http://tauri.localhost, https://tauri.localhost in CORS origins
- Tauri CORS: _TAURI env var toggle with allow_origin_regex for secure WebView access
- build.ps1: auto-copy NSIS installer to dist/ on build
- CUA-NSIS: config-driven smoke test (`scripts/cua-smoke.py`, `scripts/cua-nsis-config.json`)
- CUA-NSIS: `just build-native` + `just cua-nsis-test` recipes
- CUA-NSIS: 11-phase smoke (install, launch, WebView OCR, feature route, diagnostics, uninstall)
- CUA-NSIS: local certification — all 11 phases pass locally (2026-06-14)

### Changed
- CORS: allow_origins=["*"] → explicit origins list for Tauri webview compatibility
# Changelog — jellyfin-mcp

## Changes from 2026-10-10 (part of 0.1.1)
- Security: transport.py CORS wildcard replaced with explicit origins + unconditional regex (was allow_origins ["*"]).
- Packaging: mcpb/manifest.json ${PWD} replaced with ${__dirname} (Desktop does not expand PWD).
- Lint: removed S110/S112 from ruff ignore; fixed 4 silent except-pass into logger.debug (rag x2, transport probe, ws listener).
- Launcher: start.ps1 port-zombie clear + TCP readiness poll + WorkingDirectory + BackendOnly support.
- Session ctx: .cursorrules/.windsurfrules/.claude-plugin/hooks/copilot-instructions added.
- Docs: docs/ONBOARDING.md (Jellyfin URL+key flow). Reports: docs/assess-reports/2026-10-10.md.
- Hygiene: .gitignore covers reports/*.mcpb/*.bak; old justfile/scripts .bak staged for removal.

## Changes from 2026-05-22 (part of 0.1.1)

- Complete Tauri 2.0 stack: PyInstaller one-file sidecar, build-sidecar.ps1, icon generator
- Next.js static export for Tauri; client-side dashboard pages; `API_BASE` for production
- Just recipes: `tauri-build`, `tauri-dev`, `tauri-sidecar`

## 0.1.0

- Initial release: 22 portmanteau MCP tools, Next.js webapp, WebSocket playback dashboard
