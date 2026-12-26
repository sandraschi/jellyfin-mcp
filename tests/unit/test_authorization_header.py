"""Issue #2: Jellyfin 12 rejects the legacy X-Emby-Token header by default."""

import ast
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from jellyfin_mcp.auth import authorization_header
from jellyfin_mcp.services.jellyfin_service import JellyfinService
from jellyfin_mcp.services.websocket_service import WebSocketService

REPO = Path(__file__).resolve().parents[2]
LEGACY = ("X-Emby-Token", "X-Emby-Authorization", "X-MediaBrowser-Token")


def test_header_uses_the_mediabrowser_scheme_with_quoted_token():
    headers = authorization_header("abc123")
    assert set(headers) == {"Authorization"}
    value = headers["Authorization"]
    assert value.startswith("MediaBrowser ")
    assert 'Token="abc123"' in value
    assert 'Client="jellyfin-mcp"' in value
    for field in ("Device=", "DeviceId=", "Version="):
        assert field in value


def test_header_escapes_characters_that_would_break_the_field_list():
    value = authorization_header('a"b,c')["Authorization"]
    assert 'Token="a%22b%2Cc"' in value


@pytest.mark.asyncio
async def test_rest_client_is_built_with_the_authorization_header():
    service = JellyfinService("http://localhost:8096", "test-key", timeout=10)
    response = MagicMock()
    response.json.return_value = {"Version": "12.4.0"}
    client = AsyncMock()
    client.get = AsyncMock(return_value=response)

    with patch("httpx.AsyncClient", return_value=client) as ctor:
        await service.connect()

    headers = ctor.call_args.kwargs["headers"]
    assert headers == authorization_header("test-key")


@pytest.mark.asyncio
async def test_websocket_connects_with_the_authorization_header():
    service = WebSocketService("http://localhost:8096", "test-key")
    session = MagicMock()
    session.ws_connect = AsyncMock(side_effect=RuntimeError("stop here"))

    with patch("aiohttp.ClientSession", return_value=session):
        await service.start()

    assert session.ws_connect.call_args.kwargs["headers"] == authorization_header("test-key")


def test_no_python_source_sends_a_legacy_header():
    offenders = []
    for folder in ("src", "webapp/backend", "scripts"):
        for path in (REPO / folder).rglob("*.py"):
            if ".venv" in path.parts or "node_modules" in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and node.value in LEGACY:
                    offenders.append(f"{path.relative_to(REPO)}:{node.lineno}")
    assert offenders == []
