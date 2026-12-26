"""Jellyfin authorization header.

Jellyfin 12 switches the legacy token headers (X-Emby-Token and friends) off by
default, so every request carries the documented ``Authorization: MediaBrowser``
header instead. It is accepted by Jellyfin 10.x as well.
"""

import platform
import uuid
from urllib.parse import quote

from . import __version__

CLIENT_NAME = "jellyfin-mcp"


def _field(value: str) -> str:
    """Percent-encode a value so quotes and commas cannot break the field list."""
    return quote(value, safe="")


def authorization_header(api_key: str) -> dict[str, str]:
    """Headers that authenticate a request with an API key or access token."""
    device = platform.node() or "server"
    device_id = uuid.uuid5(uuid.NAMESPACE_DNS, f"{CLIENT_NAME}.{device}").hex
    value = (
        f'MediaBrowser Client="{CLIENT_NAME}", Device="{_field(device)}", '
        f'DeviceId="{device_id}", Version="{_field(__version__)}", Token="{_field(api_key)}"'
    )
    return {"Authorization": value}
