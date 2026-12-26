"""The web backend that the webapp and the installed desktop app talk to."""

import os
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "webapp" / "backend"))

from app import main, paths  # noqa: E402

ORIGIN = {"Origin": "http://tauri.localhost"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    for name in ("JELLYFIN_API_KEY", "JELLYFIN_TOKEN", "JELLYFIN_SERVER_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("JELLYFIN_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    return TestClient(main.app)


def test_request_log_counts_requests_without_query_or_health(client):
    before = client.get("/api/v1/request-log").json()["count"]
    client.get("/health")
    client.get("/api/help/tools?secret=abc")
    data = client.get("/api/v1/request-log").json()
    assert data["count"] == before + 1
    assert data["requests"][-1] == {"method": "GET", "path": "/api/help/tools", "status": 200}


def test_missing_api_key_is_explained(client):
    response = client.get("/api/libraries", headers=ORIGIN)
    assert response.status_code == 500
    assert "Settings" in response.json()["detail"]
    assert response.headers["access-control-allow-origin"] == ORIGIN["Origin"]


def test_settings_are_saved_for_the_installed_app(client, tmp_path):
    # Set through monkeypatch in the fixture, so the changed values are undone afterwards.
    saved = client.post("/api/settings/", json={"JELLYFIN_URL": "http://127.0.0.1:9"}, headers=ORIGIN)
    assert saved.status_code == 200
    assert paths.env_file() == tmp_path / "ai.fleet.jellyfin-mcp" / ".env"
    assert paths.env_file().read_text(encoding="utf-8") == "JELLYFIN_URL=http://127.0.0.1:9\n"


@pytest.mark.parametrize("body", [{"PATH": "x"}, {"JELLYFIN_URL": "http://a\nPATH=x"}])
def test_settings_reject_other_names_and_line_breaks(client, body):
    before = os.environ.get("PATH")
    assert client.post("/api/settings/", json=body).status_code == 422
    assert os.environ.get("PATH") == before
    assert not paths.env_file().exists()


def test_mcp_answers_with_its_tools(monkeypatch):
    monkeypatch.setenv("JELLYFIN_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("JELLYFIN_API_KEY", "")
    headers = {"Accept": "application/json, text/event-stream"}
    with TestClient(main.app, base_url="http://127.0.0.1:10934") as running:
        deadline = time.monotonic() + 120
        while not running.get("/mcp/status").json()["loaded"] and time.monotonic() < deadline:
            time.sleep(0.2)
        hello = running.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            },
        )
        assert hello.status_code == 200
        headers["mcp-session-id"] = hello.headers["mcp-session-id"]
        tools = running.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert "jellyfin_library" in tools.text
