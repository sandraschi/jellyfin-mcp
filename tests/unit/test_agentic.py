"""jellyfin_agentic through a real MCP client and the real sampling handler; only the LLM's HTTP replies are canned (BUG-119)."""

import json
from unittest.mock import AsyncMock

import httpx2 as httpx  # the HTTP client the openai SDK uses
import pytest
from fastmcp import Client

from jellyfin_mcp.sampling import JellyfinSamplingConfig, make_sampling_handler
from jellyfin_mcp.server import mcp
from jellyfin_mcp.services.registry import set_jellyfin_service


def say(text: str) -> dict:
    return {"role": "assistant", "content": text}


def use_tool(name: str, /, **arguments) -> dict:
    call = {"id": "c1", "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}
    return {"role": "assistant", "content": None, "tool_calls": [call]}


@pytest.fixture(autouse=True)
def no_real_server(monkeypatch):
    """The lifespan and the service registry must not reach the developer's Jellyfin from .env."""

    def no_settings():
        raise RuntimeError("no Jellyfin server in unit tests")

    monkeypatch.setattr("jellyfin_mcp.config.get_settings", no_settings)
    yield
    set_jellyfin_service(None)


def use_llm(monkeypatch, answer) -> None:
    """Install the real sampling handler with ``answer`` in place of the network."""
    handler = make_sampling_handler(JellyfinSamplingConfig(base_url="http://llm.test/v1", model="test-model"))
    http = httpx.AsyncClient(transport=httpx.MockTransport(answer))
    handler.client = handler.client.with_options(http_client=http)
    monkeypatch.setattr(mcp, "sampling_handler", handler)


@pytest.fixture
def llm(monkeypatch, mock_jellyfin_service):
    """Return a function that scripts the model's replies and gives back the requests it received."""
    set_jellyfin_service(mock_jellyfin_service)

    def script(*replies: dict) -> list[dict]:
        requests: list[dict] = []

        def answer(request: httpx.Request) -> httpx.Response:
            requests.append(json.loads(request.content))
            message = replies[min(len(requests), len(replies)) - 1]
            reason = "tool_calls" if message.get("tool_calls") else "stop"
            return httpx.Response(
                200,
                json={
                    "id": "x",
                    "object": "chat.completion",
                    "created": 0,
                    "model": "test-model",
                    "choices": [{"index": 0, "message": message, "finish_reason": reason}],
                },
            )

        use_llm(monkeypatch, answer)
        return requests

    return script


async def ask(**arguments) -> dict:
    async with Client(mcp) as client:
        return json.loads((await client.call_tool("jellyfin_agentic", arguments)).content[0].text)


async def test_natural_query_lets_the_model_search_the_library(llm, mock_jellyfin_service):
    mock_jellyfin_service.search = AsyncMock(return_value={"SearchHints": [{"Name": "Solaris"}]})
    requests = llm(use_tool("jellyfin_search", operation="search", query="sci-fi"), say("You own Solaris."))

    reply = await ask(operation="natural_query", prompt="What sci-fi movies do I own?")

    assert reply["success"] is True, reply
    assert reply["data"]["response"] == "You own Solaris."
    assert reply["steps"] == ["jellyfin_search"]
    mock_jellyfin_service.search.assert_awaited_once()
    assert requests[0]["model"] == "test-model"
    assert "Solaris" in json.dumps(requests[1]["messages"])  # the search result went back to the model


async def test_the_model_gets_no_tool_that_can_delete(llm):
    requests = llm(say("ok"))
    await ask(operation="natural_query", prompt="hi")
    await ask(operation="workflow", prompt="hi")
    query, workflow = ({t["function"]["name"] for t in r["tools"]} for r in requests)
    flagged = {t.name for t in await mcp.list_tools() if t.annotations and t.annotations.readOnlyHint}
    assert query == flagged
    assert workflow == flagged | {"create_playlist"}


async def test_workflow_creates_a_playlist(llm, mock_jellyfin_service):
    mock_jellyfin_service.create_playlist = AsyncMock(return_value={"Id": "p1"})
    llm(use_tool("create_playlist", name="Weekend", item_ids=["a", "b"]), say("Done."))
    reply = await ask(operation="workflow", prompt="Make a weekend playlist")
    assert reply["success"] is True, reply
    assert reply["steps"] == ["create_playlist"]
    mock_jellyfin_service.create_playlist.assert_awaited_once_with(name="Weekend", item_ids=["a", "b"], user_id="user1")


async def test_playlist_owner_must_be_named_when_there_are_several_users(llm, mock_jellyfin_service):
    mock_jellyfin_service.get_users = AsyncMock(return_value=[{"Id": "1", "Name": "ann"}, {"Id": "2", "Name": "bob"}])
    mock_jellyfin_service.create_playlist = AsyncMock()
    requests = llm(use_tool("create_playlist", name="W", item_ids=["a"]), say("Whose playlist?"))
    await ask(operation="workflow", prompt="Make a playlist")
    mock_jellyfin_service.create_playlist.assert_not_awaited()
    assert "ann, bob" in json.dumps(requests[1]["messages"])


async def test_a_model_that_never_finishes_is_stopped(llm):
    requests = llm(use_tool("jellyfin_help", operation="status"))
    reply = await ask(operation="natural_query", prompt="loop")
    assert reply["success"] is False
    assert reply["error_code"] == "TOO_MANY_STEPS"
    assert len(requests) <= 20


async def test_unreachable_model_is_reported(monkeypatch):
    def refuse(request):
        raise httpx.ConnectError("refused", request=request)

    use_llm(monkeypatch, refuse)
    reply = await ask(operation="natural_query", prompt="hi")
    assert reply["success"] is False
    assert "JELLYFIN_SAMPLING_BASE_URL" in json.dumps(reply)


async def test_batch_does_not_pretend(llm):
    reply = await ask(operation="batch", prompt="Refresh everything")
    assert reply["success"] is False
    assert reply["error_code"] == "NOT_IMPLEMENTED"
