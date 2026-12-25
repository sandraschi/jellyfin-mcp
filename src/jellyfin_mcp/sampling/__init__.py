"""Sampling configuration and handler for jellyfin-mcp."""

import os

from fastmcp.client.sampling.handlers.openai import OpenAISamplingHandler
from openai import AsyncOpenAI


class JellyfinSamplingConfig:
    """Configuration for LLM sampling."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434/v1",
        model: str = "llama3.2",
        api_key: str | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key

    @classmethod
    def from_env(cls) -> "JellyfinSamplingConfig":
        return cls(
            base_url=os.getenv("JELLYFIN_SAMPLING_BASE_URL", os.getenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")),
            model=os.getenv("JELLYFIN_SAMPLING_MODEL", os.getenv("LLM_MODEL", "llama3.2")),
            api_key=os.getenv("JELLYFIN_SAMPLING_API_KEY", os.getenv("LLM_API_KEY")),
        )


def make_sampling_handler(config: JellyfinSamplingConfig) -> OpenAISamplingHandler:
    """Return FastMCP's sampling handler for the configured OpenAI-compatible endpoint."""
    client = AsyncOpenAI(
        base_url=config.base_url,
        api_key=config.api_key or "not-needed",  # local servers ignore it, the SDK insists on one
        timeout=120.0,
        max_retries=0,
    )
    return OpenAISamplingHandler(default_model=config.model, client=client)
