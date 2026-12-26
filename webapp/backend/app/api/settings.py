"""Settings management API endpoints."""

import os

from fastapi import APIRouter, HTTPException

from ..paths import env_file

router = APIRouter()

SETTING_KEYS = (
    "JELLYFIN_URL",
    "JELLYFIN_SERVER_URL",
    "JELLYFIN_API_KEY",
    "JELLYFIN_TOKEN",
    "JELLYFIN_WS_ENABLED",
    "LLM_BASE_URL",
    "LLM_API_KEY",
    "LLM_PROVIDER",
    "LLM_MODEL",
    "RAG_CHUNK_SIZE",
    "RAG_CHUNK_OVERLAP",
)


@router.get("/")
async def get_settings():
    """Get current backend settings (redacted API keys)."""
    values = {}
    for k in SETTING_KEYS:
        v = os.getenv(k)
        if v:
            if "KEY" in k or "TOKEN" in k:
                values[k] = v[:4] + "..." if len(v) > 4 else "****"
            else:
                values[k] = v
    return {"success": True, "data": values}


@router.post("/")
async def update_settings(data: dict):
    """Update backend settings (writes to .env file)."""
    changes = {key.upper(): str(value).strip() for key, value in data.items()}
    unknown = sorted(set(changes) - set(SETTING_KEYS))
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown settings: {', '.join(unknown)}")
    if any("\n" in value or "\r" in value for value in changes.values()):
        raise HTTPException(status_code=422, detail="A setting cannot contain a line break")
    try:
        settings_file = env_file()
        lines = settings_file.read_text(encoding="utf-8").splitlines() if settings_file.exists() else []

        for key, value in changes.items():
            os.environ[key] = value
            found = False
            for i, line in enumerate(lines):
                if line.startswith(f"{key}="):
                    lines[i] = f"{key}={value}"
                    found = True
                    break
            if not found:
                lines.append(f"{key}={value}")

        settings_file.parent.mkdir(parents=True, exist_ok=True)
        settings_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return {"success": True, "message": "Settings saved", "data": {"updated": list(changes)}}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
