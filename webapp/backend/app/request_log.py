"""Bounded log of answered HTTP requests, read by the installer test.

`GET /api/v1/request-log` proves that the app window really reaches this backend.
Only method, path and status are kept: no query strings, headers or bodies.
"""

from __future__ import annotations

from collections import deque
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_LOG_PATH = "/api/v1/request-log"


class RequestLogMiddleware:
    """Plain ASGI middleware, so event streams pass through unbuffered."""

    def __init__(self, app: ASGIApp, entries: deque[dict[str, Any]], counter: list[int]) -> None:
        self.app = app
        self.entries = entries
        self.counter = counter

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        if scope["type"] != "http" or path == REQUEST_LOG_PATH or path.endswith("/health"):
            await self.app(scope, receive, send)
            return

        async def send_logged(message: Message) -> None:
            if message["type"] == "http.response.start":
                self.counter[0] += 1
                self.entries.append({"method": scope["method"], "path": path, "status": message["status"]})
            await send(message)

        await self.app(scope, receive, send_logged)


def new_request_log(maxlen: int = 200) -> tuple[deque[dict[str, Any]], list[int]]:
    """Fresh (entries, counter) pair for one app instance."""
    return deque(maxlen=maxlen), [0]
