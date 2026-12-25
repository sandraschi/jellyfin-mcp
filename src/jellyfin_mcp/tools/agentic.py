"""jellyfin_agentic: let a language model answer questions about the library, or work through a task, with real tools.

Registered via register_agentic_jellyfin_tools(mcp) in server.py.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastmcp import Context
from fastmcp.server.sampling import SamplingTool
from pydantic import Field

from ..services.registry import get_jellyfin_service
from ..utils import get_logger

logger = get_logger(__name__)

MAX_STEPS = 15
_SYSTEM_PROMPT = (
    "You are an assistant for a Jellyfin media server. Use the tools to look things up in the user's library; "
    "never state what the library contains without having looked. Answer concisely."
)


async def create_playlist(name: str, item_ids: list[str], user_name: str | None = None) -> dict[str, Any]:
    """Create a playlist from item IDs found with the other tools. user_name is needed when there are several users."""
    jf = await get_jellyfin_service()
    users = await jf.get_users()
    owners = [u for u in users if user_name is None or u["Name"].lower() == user_name.lower()]
    if len(owners) != 1:
        return {"success": False, "error": f"Name one user as user_name: {', '.join(u['Name'] for u in users)}"}
    data = await jf.create_playlist(name=name, item_ids=item_ids, user_id=owners[0]["Id"])
    return {"success": True, "data": data}


async def _run(ctx: Context, prompt: str, tools: list[Any]) -> tuple[str | None, list[str]]:
    """Let the model call tools until it answers. Returns (answer, names of the tools used); no answer after MAX_STEPS."""
    used: list[str] = []
    messages: Any = prompt
    for _ in range(MAX_STEPS):
        step = await ctx.sample_step(messages, system_prompt=_SYSTEM_PROMPT, tools=tools, max_tokens=2000)
        if not step.is_tool_use:
            return step.text or "", used
        used += [call.name for call in step.tool_calls]
        messages = step.history
    return None, used


def register_agentic_jellyfin_tools(mcp):
    """Register the jellyfin_agentic tool."""

    @mcp.tool(version="1.0.0", annotations={"readOnlyHint": False, "destructiveHint": False})
    async def jellyfin_agentic(
        ctx: Context,
        operation: Annotated[
            Literal["workflow", "natural_query", "batch"],
            Field(description="Agentic operation to perform."),
        ],
        prompt: Annotated[
            str | None,
            Field(description="Natural language instruction for the LLM to execute."),
        ] = None,
        context: Annotated[
            str | None,
            Field(description="Additional context or constraints for the operation."),
        ] = None,
    ) -> dict[str, Any]:
        """Let a language model answer questions about the library or work through a task.

        - natural_query: Answer a question. The model can only use read-only tools.
        - workflow: Work through a task. The model can also create playlists. It cannot change or
          delete anything else.
        - batch: Not implemented yet.

        ## Return Format
        {"success": bool, "operation": str, "data": {"prompt": str, "response": str}, "steps": [tool names]}

        ## Examples
        - jellyfin_agentic(operation="natural_query", prompt="What sci-fi movies do I own?")
        - jellyfin_agentic(operation="workflow", prompt="Find unwatched episodes and create a playlist")
        """
        if operation == "batch":
            return {
                "success": False,
                "operation": operation,
                "error": "batch is not implemented. Use workflow, or call the tools directly.",
                "error_code": "NOT_IMPLEMENTED",
            }
        if not prompt:
            return {"success": False, "error": f"prompt is required for {operation}", "error_code": "MISSING_PROMPT"}

        tools: list[Any] = [
            SamplingTool.from_callable_tool(tool)
            for tool in await mcp.list_tools()
            if tool.annotations and tool.annotations.readOnlyHint
        ]
        if operation == "workflow":
            tools.append(create_playlist)

        try:
            answer, steps = await _run(ctx, f"{prompt}\n\nContext: {context}" if context else prompt, tools)
        except Exception as e:
            logger.exception("Error in jellyfin_agentic operation '%s':", operation)
            return {
                "success": False,
                "operation": operation,
                "error": str(e) or type(e).__name__,
                "error_code": "EXECUTION_ERROR",
                "suggestions": [
                    "Check that the LLM at JELLYFIN_SAMPLING_BASE_URL runs and has JELLYFIN_SAMPLING_MODEL",
                    "The model must support tool calling",
                ],
            }
        if answer is None:
            return {
                "success": False,
                "operation": operation,
                "error": f"The model did not finish within {MAX_STEPS} steps.",
                "error_code": "TOO_MANY_STEPS",
                "steps": steps,
            }
        return {
            "success": True,
            "operation": operation,
            "data": {"prompt": prompt, "response": answer},
            "steps": steps,
        }

    logger.info("Registered jellyfin_agentic tool")
