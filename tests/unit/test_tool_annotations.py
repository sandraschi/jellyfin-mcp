"""MCP clients may run read-only tools without asking, so the flag must be true (fleet BUG-114).

A tool counts as read-only only if none of its operations changes anything.
Add a tool here after checking every operation it has.
"""

from jellyfin_mcp.server import mcp

READ_ONLY_TOOLS = {
    "jellyfin_arr_stack",
    "jellyfin_enrichment",
    "jellyfin_help",
    "jellyfin_recommend",
    "jellyfin_reporting",
    "jellyfin_search",
}
# delete/update, restart/shutdown, kill, purge/reindex
DESTRUCTIVE_TOOLS = {"jellyfin_media", "jellyfin_server", "jellyfin_streaming", "jellyfin_rag"}


async def test_only_checked_tools_are_flagged_read_only():
    tools = await mcp.list_tools()
    flagged = {t.name for t in tools if t.annotations and t.annotations.readOnlyHint}
    assert flagged == READ_ONLY_TOOLS


async def test_tools_that_delete_or_stop_things_are_flagged_destructive():
    tools = {t.name: t for t in await mcp.list_tools()}
    for name in DESTRUCTIVE_TOOLS:
        assert tools[name].annotations.destructiveHint is True, name
