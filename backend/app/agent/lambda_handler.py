"""AWS Lambda executor for an Amazon Bedrock Agents OpenAPI action group.

This is an action-group executor adapter, not a self-hosted LLM loop.
It accepts only the four declared API paths and routes through the same
pre-network authorization layer used by the FastAPI prototype.
"""
from __future__ import annotations

import asyncio
import json
from typing import Any

from app.security.tool_router import ToolAuthorizationError, dispatch_tool
from app.tools.handlers import TOOL_HANDLERS
from app.tools.open_meteo import DataUnavailableError

PATH_TO_TOOL = {
    "/get_marine_conditions": "get_marine_conditions",
    "/get_wind_conditions": "get_wind_conditions",
    "/assess_hazard": "assess_hazard",
    "/compare_locations": "compare_locations",
}


def _parse_properties(event: dict[str, Any]) -> dict[str, Any]:
    body = (
        event.get("requestBody", {})
        .get("content", {})
        .get("application/json", {})
        .get("properties", [])
    )
    if not isinstance(body, list):
        raise ValueError("Invalid Bedrock action-group request body")
    arguments: dict[str, Any] = {}
    for prop in body:
        if not isinstance(prop, dict) or not isinstance(prop.get("name"), str):
            raise ValueError("Invalid action-group property")
        value = prop.get("value")
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith(("{", "[")):
                try:
                    value = json.loads(stripped)
                except json.JSONDecodeError as exc:
                    raise ValueError("Malformed structured tool argument") from exc
        arguments[prop["name"]] = value

    # Some event shapes place scalar arguments in the top-level parameters list.
    for parameter in event.get("parameters", []):
        if isinstance(parameter, dict) and isinstance(parameter.get("name"), str):
            arguments.setdefault(parameter["name"], parameter.get("value"))

    for key in ("lat", "lon"):
        if key in arguments:
            try:
                arguments[key] = float(arguments[key])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{key} must be numeric") from exc

    if "points" in arguments:
        points = arguments["points"]
        if isinstance(points, str):
            try:
                points = json.loads(points)
            except json.JSONDecodeError as exc:
                raise ValueError("points must be a JSON array") from exc
        if not isinstance(points, list):
            raise ValueError("points must be an array")
        normalized = []
        for point in points:
            if not isinstance(point, dict):
                raise ValueError("Each point must be an object")
            try:
                normalized.append({"lat": float(point["lat"]), "lon": float(point["lon"])})
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("Each point requires numeric lat and lon") from exc
        arguments["points"] = normalized
    return arguments


def _response(event: dict[str, Any], status: int, body: dict[str, Any]) -> dict[str, Any]:
    return {
        "messageVersion": "1.0",
        "response": {
            "actionGroup": event.get("actionGroup", "MaritimeSentinelTools"),
            "apiPath": event.get("apiPath", ""),
            "httpMethod": event.get("httpMethod", "POST"),
            "httpStatusCode": status,
            "responseBody": {"application/json": {"body": json.dumps(body)}},
        },
        "sessionAttributes": event.get("sessionAttributes", {}),
        "promptSessionAttributes": event.get("promptSessionAttributes", {}),
    }


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Execute a Bedrock Agents action-group event using the strict tool router."""
    if not isinstance(event, dict) or event.get("messageVersion") != "1.0":
        return _response(event if isinstance(event, dict) else {}, 400, {"error": "Unsupported event"})
    path = event.get("apiPath")
    method = event.get("httpMethod")
    tool_name = PATH_TO_TOOL.get(path) if method == "POST" else None
    if tool_name is None:
        return _response(event, 403, {"error": "Action is not allowlisted"})

    try:
        arguments = _parse_properties(event)
        result = dispatch_tool(tool_name, arguments, TOOL_HANDLERS)
        if hasattr(result, "__await__"):
            result = asyncio.run(result)
        return _response(event, 200, {"tool": tool_name, "result": result})
    except ToolAuthorizationError:
        return _response(event, 403, {"error": "Tool invocation is not authorized"})
    except (TypeError, ValueError):
        return _response(event, 400, {"error": "Invalid tool arguments"})
    except DataUnavailableError:
        return _response(event, 503, {"error": "Required data source is unavailable"})
    except Exception:
        # Never return exception text, environment values, or stack traces to the agent.
        return _response(event, 500, {"error": "Tool execution failed"})
