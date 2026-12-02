"""Strict allowlist for the only tools an agent may invoke.

This router is a technical enforcement layer. It must run before any network call.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

ALLOWED_TOOLS = frozenset({
    "get_marine_conditions",
    "get_wind_conditions",
    "assess_hazard",
    "compare_locations",
})


class ToolAuthorizationError(ValueError):
    """Raised when a requested tool is not explicitly allowlisted."""


def authorize_tool(name: str, arguments: dict[str, Any]) -> None:
    """Reject unauthorized tool names and malformed top-level arguments."""
    if name not in ALLOWED_TOOLS:
        raise ToolAuthorizationError(f"Tool is not allowlisted: {name}")

    if not isinstance(arguments, dict):
        raise ToolAuthorizationError("Tool arguments must be an object")

    if name in {"get_marine_conditions", "get_wind_conditions", "assess_hazard"}:
        if set(arguments) != {"lat", "lon"}:
            raise ToolAuthorizationError("Expected exactly lat and lon")
        _validate_coordinate(arguments["lat"], "lat", -90.0, 90.0)
        _validate_coordinate(arguments["lon"], "lon", -180.0, 180.0)
        return

    if name == "compare_locations":
        if set(arguments) != {"points"}:
            raise ToolAuthorizationError("Expected exactly points")
        points = arguments["points"]
        if not isinstance(points, list) or not 1 <= len(points) <= 5:
            raise ToolAuthorizationError("points must contain between 1 and 5 coordinates")
        for point in points:
            if not isinstance(point, dict) or set(point) != {"lat", "lon"}:
                raise ToolAuthorizationError("Each point must contain exactly lat and lon")
            _validate_coordinate(point["lat"], "lat", -90.0, 90.0)
            _validate_coordinate(point["lon"], "lon", -180.0, 180.0)


def _validate_coordinate(value: Any, name: str, minimum: float, maximum: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ToolAuthorizationError(f"{name} must be numeric")
    if not minimum <= float(value) <= maximum:
        raise ToolAuthorizationError(f"{name} must be between {minimum} and {maximum}")


def dispatch_tool(
    name: str,
    arguments: dict[str, Any],
    handlers: dict[str, Callable[..., Any]],
) -> Any:
    """Authorize first, then dispatch only to a registered allowlisted handler."""
    authorize_tool(name, arguments)
    handler = handlers.get(name)
    if handler is None:
        raise ToolAuthorizationError(f"No handler registered for allowlisted tool: {name}")
    return handler(**arguments)
