"""FastAPI app with a same-origin dashboard."""
from __future__ import annotations

import hmac
import os
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from app.agent.agentcore_client import AgentCoreInvocationError, invoke_agentcore
from app.security.tool_router import ToolAuthorizationError, dispatch_tool
from app.tools.handlers import TOOL_HANDLERS
from app.tools.open_meteo import DataUnavailableError

ROOT = Path(__file__).resolve().parents[3]
app = FastAPI(
    title="MARITIME SENTINEL AI",
    version="0.2.0",
    description="Prototype maritime conditions screening. Not for navigation decisions or emergency alerting.",
)


class ToolRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    arguments: dict[str, Any]


class AgentChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str = Field(min_length=1, max_length=4000)
    session_id: str | None = Field(default=None, max_length=100)


def require_api_token(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    expected = os.getenv("APP_API_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="API authentication is not configured")
    if (
        not x_api_key
        or not x_api_key.isascii()
        or not hmac.compare_digest(x_api_key, expected)
    ):
        raise HTTPException(status_code=401, detail="Unauthorized")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "mode": "prototype"}


@app.get("/")
async def dashboard() -> FileResponse:
    return FileResponse(ROOT / "frontend" / "index.html")


@app.post("/tools/{tool_name}")
async def invoke_tool(
    tool_name: str,
    request: ToolRequest,
    _: Any = Depends(require_api_token),
) -> Any:
    try:
        result = dispatch_tool(tool_name, request.arguments, TOOL_HANDLERS)
        if hasattr(result, "__await__"):
            result = await result
        return result
    except ToolAuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except DataUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail="Required data source is unavailable",
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/agent/chat")
def agent_chat(
    request: AgentChatRequest,
    _: Any = Depends(require_api_token),
) -> dict[str, Any]:
    try:
        return invoke_agentcore(request.prompt, request.session_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AgentCoreInvocationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


app.mount("/assets", StaticFiles(directory=ROOT / "frontend" / "assets"), name="assets")
