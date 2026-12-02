"""Minimal API exposing only the four allowlisted tools."""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict

from app.security.tool_router import ToolAuthorizationError, dispatch_tool
from app.tools.handlers import TOOL_HANDLERS
from app.tools.open_meteo import DataUnavailableError
from app.agent.agentcore_client import AgentCoreInvocationError, invoke_agentcore

app = FastAPI(
    title="MARITIME SENTINEL AI",
    version="0.1.0",
    description=(
        "Prototype maritime conditions screening. Not for navigation decisions "
        "or emergency alerting."
    ),
)


class ToolRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    arguments: dict[str, Any]


class AgentChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str
    session_id: str | None = None


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "mode": "prototype"}


@app.post("/tools/{tool_name}")
async def invoke_tool(tool_name: str, request: ToolRequest) -> Any:
    try:
        result = dispatch_tool(tool_name, request.arguments, TOOL_HANDLERS)
        if hasattr(result, "__await__"):
            result = await result
        return result
    except ToolAuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except DataUnavailableError as exc:
        raise HTTPException(status_code=503, detail="Required data source is unavailable") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/agent/chat")
def agent_chat(request: AgentChatRequest) -> dict[str, Any]:
    """Invoke the configured AgentCore managed harness."""
    try:
        return invoke_agentcore(request.prompt, request.session_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AgentCoreInvocationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
