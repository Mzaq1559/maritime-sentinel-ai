"""Client for the Amazon Bedrock AgentCore managed harness.

The harness owns the model/orchestration loop. Its four inline functions are
handed back to this backend for execution through the exact allowlist router.
No browser, shell, filesystem, arbitrary MCP, or code-interpreter tool is selected; allowedTools is restricted on every invocation.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import uuid
from typing import Any

from app.security.output_validator import validate_agent_output
from app.security.tool_router import ALLOWED_TOOLS, ToolAuthorizationError, dispatch_tool
from app.tools.handlers import TOOL_HANDLERS

ALLOWED_TOOL_SELECTORS = [
    "@get_marine_conditions",
    "@get_wind_conditions",
    "@assess_hazard",
    "@compare_locations",
]

COORDINATE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "lat": {"type": "number", "minimum": -90, "maximum": 90},
        "lon": {"type": "number", "minimum": -180, "maximum": 180},
    },
    "required": ["lat", "lon"],
}

INLINE_TOOLS = [
    {
        "type": "inline_function",
        "name": "get_marine_conditions",
        "config": {
            "inlineFunction": {
                "description": "Retrieve sourced marine wave height, period, and direction forecast for one coordinate.",
                "inputSchema": COORDINATE_SCHEMA,
            }
        },
    },
    {
        "type": "inline_function",
        "name": "get_wind_conditions",
        "config": {
            "inlineFunction": {
                "description": "Retrieve sourced wind speed and direction forecast for one coordinate.",
                "inputSchema": COORDINATE_SCHEMA,
            }
        },
    },
    {
        "type": "inline_function",
        "name": "assess_hazard",
        "config": {
            "inlineFunction": {
                "description": "Run deterministic prototype wave-and-wind screening for one coordinate. Not an official marine warning.",
                "inputSchema": COORDINATE_SCHEMA,
            }
        },
    },
    {
        "type": "inline_function",
        "name": "compare_locations",
        "config": {
            "inlineFunction": {
                "description": "Compare deterministic screening for one to five coordinates.",
                "inputSchema": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "points": {
                            "type": "array",
                            "minItems": 1,
                            "maxItems": 5,
                            "items": COORDINATE_SCHEMA,
                        }
                    },
                    "required": ["points"],
                },
            }
        },
    },
]

MAX_TOOL_ROUNDS = 8
SAFE_FAILURE = "I can't complete a verified maritime briefing from the available data right now. Screening only; not for navigation decisions."


class AgentCoreInvocationError(RuntimeError):
    """Raised when the managed harness cannot be invoked safely."""


def _session_id(value: str | None) -> str:
    session = value or str(uuid.uuid4())
    if not re.fullmatch(r"[A-Za-z0-9_-]{33,100}", session):
        raise ValueError("session_id must be 33–100 letters, digits, underscores, or hyphens")
    return session


def _read_stream(response: dict[str, Any]) -> tuple[str, list[dict[str, Any]], str | None]:
    text_parts: list[str] = []
    pending: dict[int, dict[str, Any]] = {}
    stop_reason: str | None = None

    for event in response.get("stream", []):
        if "runtimeClientError" in event:
            raise AgentCoreInvocationError("AgentCore reported a runtime error")
        if "validationException" in event or "internalServerException" in event:
            raise AgentCoreInvocationError("AgentCore rejected or failed the invocation")

        start_event = event.get("contentBlockStart")
        if isinstance(start_event, dict):
            index = start_event.get("contentBlockIndex")
            tool_start = start_event.get("start", {}).get("toolUse")
            if isinstance(index, int) and isinstance(tool_start, dict):
                pending[index] = {
                    "name": tool_start.get("name"),
                    "toolUseId": tool_start.get("toolUseId"),
                    "type": tool_start.get("type", "tool_use"),
                    "input_parts": [],
                    "input_object": tool_start.get("input"),
                }

        delta_event = event.get("contentBlockDelta")
        if isinstance(delta_event, dict):
            index = delta_event.get("contentBlockIndex")
            delta = delta_event.get("delta", {})
            if isinstance(delta, dict) and isinstance(delta.get("text"), str):
                text_parts.append(delta["text"])
            tool_delta = delta.get("toolUse") if isinstance(delta, dict) else None
            if isinstance(index, int) and index in pending and isinstance(tool_delta, dict):
                chunk = tool_delta.get("input")
                if isinstance(chunk, str):
                    pending[index]["input_parts"].append(chunk)

        message_stop = event.get("messageStop")
        if isinstance(message_stop, dict):
            stop_reason = message_stop.get("stopReason")

    tool_calls: list[dict[str, Any]] = []
    for call in pending.values():
        raw = call.get("input_object")
        if not isinstance(raw, (dict, list)):
            raw_text = "".join(call["input_parts"])
            try:
                raw = json.loads(raw_text) if raw_text else {}
            except json.JSONDecodeError:
                raw = None
        tool_calls.append({
            "name": call.get("name"),
            "toolUseId": call.get("toolUseId"),
            "type": call.get("type", "tool_use"),
            "input": raw,
        })
    return "".join(text_parts), tool_calls, stop_reason


def _execute_inline_tool(call: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None]:
    name = call.get("name")
    tool_use_id = call.get("toolUseId")
    arguments = call.get("input")
    tool_type = call.get("type", "tool_use")

    if not isinstance(tool_use_id, str) or not tool_use_id:
        return {
            "toolUseId": str(tool_use_id or "invalid-tool-use"),
            "type": tool_type,
            "status": "error",
            "content": [{"text": "Invalid tool invocation identifier."}],
        }, None

    try:
        if name not in ALLOWED_TOOLS or not isinstance(arguments, dict):
            raise ToolAuthorizationError("Tool or arguments are not allowlisted")
        result = dispatch_tool(name, arguments, TOOL_HANDLERS)
        if hasattr(result, "__await__"):
            result = asyncio.run(result)
        # Ensure the result is JSON-safe before returning it to the managed harness.
        safe_result = json.loads(json.dumps(result, ensure_ascii=False, allow_nan=False))
        return {
            "toolUseId": tool_use_id,
            "status": "success",
            "content": [{"json": safe_result}],
        }, safe_result
    except (ToolAuthorizationError, TypeError, ValueError):
        return {
            "toolUseId": tool_use_id,
            "status": "error",
            "content": [{"text": "Tool invocation rejected because its arguments were invalid or unauthorized."}],
        }, None
    except Exception:
        return {
            "toolUseId": tool_use_id,
            "status": "error",
            "content": [{"text": "The requested data operation failed or is unavailable."}],
        }, None


def invoke_agentcore(
    prompt: str,
    session_id: str | None = None,
    *,
    harness_arn: str | None = None,
    client: Any = None,
) -> dict[str, Any]:
    """Invoke AgentCore Harness and execute only the four approved inline tools."""
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 4000:
        raise ValueError("prompt must contain 1–4000 characters")
    session = _session_id(session_id)
    arn = harness_arn or os.getenv("AGENTCORE_HARNESS_ARN")
    if not arn:
        raise AgentCoreInvocationError("AgentCore harness ARN is not configured")

    if client is None:
        try:
            import boto3
        except ImportError as exc:
            raise AgentCoreInvocationError(
                "Install the optional AgentCore dependency with pip install -e '.[agentcore]'"
            ) from exc
        region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION")
        client = boto3.client("bedrock-agentcore", region_name=region) if region else boto3.client("bedrock-agentcore")

    messages: list[dict[str, Any]] = [{
        "role": "user",
        "content": [{"text": prompt.strip()}],
    }]
    collected_tool_results: list[dict[str, Any]] = []

    for _ in range(MAX_TOOL_ROUNDS):
        try:
            response = client.invoke_harness(
                harnessArn=arn,
                runtimeSessionId=session,
                messages=messages,
                tools=INLINE_TOOLS,
                allowedTools=ALLOWED_TOOL_SELECTORS,
                maxIterations=8,
                maxTokens=2048,
                timeoutSeconds=90,
            )
        except Exception as exc:
            raise AgentCoreInvocationError("Unable to invoke the configured AgentCore harness") from exc

        answer, calls, stop_reason = _read_stream(response)
        if stop_reason == "end_turn":
            validation = validate_agent_output(answer, collected_tool_results)
            if not validation.accepted:
                return {
                    "answer": validation.safe_fallback or SAFE_FAILURE,
                    "session_id": session,
                    "validation": "rejected",
                }
            return {
                "answer": answer.strip() or SAFE_FAILURE,
                "session_id": session,
                "validation": "accepted",
            }

        if stop_reason != "tool_use" or not calls:
            return {
                "answer": SAFE_FAILURE,
                "session_id": session,
                "validation": "incomplete",
            }

        assistant_tool_uses = []
        user_tool_results = []
        for call in calls:
            tool_use_id = call.get("toolUseId")
            tool_name = call.get("name")
            if not isinstance(tool_use_id, str) or not tool_use_id or not isinstance(tool_name, str):
                return {
                    "answer": SAFE_FAILURE,
                    "session_id": session,
                    "validation": "invalid_tool_handoff",
                }
            tool_input = call.get("input")
            if not isinstance(tool_input, dict):
                tool_input = {}
            assistant_tool_uses.append({
                "toolUse": {
                    "toolUseId": tool_use_id,
                    "name": tool_name,
                    "input": tool_input,
                }
            })
            tool_result, structured_result = _execute_inline_tool(call)
            user_tool_results.append({"toolResult": tool_result})
            if structured_result is not None:
                collected_tool_results.append(structured_result)

        # AgentCore requires the assistant toolUse and matching user toolResult
        # in the same follow-up invocation; it does not persist a partial handoff.
        assistant_content = ([{"text": answer}] if answer else []) + assistant_tool_uses
        messages = [
            {"role": "assistant", "content": assistant_content},
            {"role": "user", "content": user_tool_results},
        ]

    return {
        "answer": SAFE_FAILURE,
        "session_id": session,
        "validation": "iteration_limit",
    }
