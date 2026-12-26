# Install jellyfin-mcp

You need a running [Jellyfin](https://jellyfin.org) server and an API key from it
(Jellyfin: **Dashboard > API Keys**). No server yet? See [docs/JELLYFIN_SERVER.md](docs/JELLYFIN_SERVER.md).

## Windows app

1. Download `jellyfin-mcp-0.1.1-setup.exe` from
   [Releases](https://github.com/sandraschi/jellyfin-mcp/releases).
2. Run it. The installer is unsigned, so Windows SmartScreen warns: choose **More info > Run anyway**.
3. Start **Jellyfin MCP** from the Start menu, open **Settings**, enter the server address and the API key,
   and save.

No Python or Node.js needed. Settings are kept in `%LOCALAPPDATA%\ai.fleet.jellyfin-mcp\.env`; the backend log is
`%LOCALAPPDATA%\ai.fleet.jellyfin-mcp\logs\backend-spawn.log`. The app uses port **11334**, so it can run next to
the developer setup (10934/10935).

If you change the address or the key, pages use it at once. MCP clients connected to
`http://127.0.0.1:11334/mcp` need a restart of the app.

## Claude Desktop

1. Install [uv](https://docs.astral.sh/uv/).
2. Download `jellyfin-mcp-0.1.1.mcpb` from [Releases](https://github.com/sandraschi/jellyfin-mcp/releases).
3. In Claude Desktop open **Settings > Extensions**, install the file and enter the server address and API key.

## From source

See [docs/INSTALL.md](docs/INSTALL.md) and [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).
