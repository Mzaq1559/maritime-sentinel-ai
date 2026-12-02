import pytest

from app.security.tool_router import (
    ALLOWED_TOOLS,
    ToolAuthorizationError,
    authorize_tool,
    dispatch_tool,
)


def test_allowlist_contains_exactly_four_tools():
    assert ALLOWED_TOOLS == {
        "get_marine_conditions",
        "get_wind_conditions",
        "assess_hazard",
        "compare_locations",
    }


@pytest.mark.parametrize("name", ["browse_web", "get_secret", "redirect_vessel", "http_request"])
def test_rejects_unapproved_tools(name):
    with pytest.raises(ToolAuthorizationError):
        authorize_tool(name, {})


def test_valid_coordinate_tool_arguments():
    authorize_tool("get_marine_conditions", {"lat": 24.86, "lon": 67.01})


@pytest.mark.parametrize(
    "arguments",
    [
        {"lat": 91, "lon": 0},
        {"lat": 0, "lon": 181},
        {"lat": True, "lon": 0},
        {"lat": 0, "lon": 0, "url": "https://example.com"},
        {"lat": 0},
    ],
)
def test_rejects_invalid_coordinate_arguments(arguments):
    with pytest.raises(ToolAuthorizationError):
        authorize_tool("get_wind_conditions", arguments)


def test_compare_locations_caps_points_at_five():
    points = [{"lat": 0, "lon": 0}] * 6
    with pytest.raises(ToolAuthorizationError):
        authorize_tool("compare_locations", {"points": points})


def test_dispatch_rejects_before_handler_is_called():
    called = False

    def forbidden_handler(**kwargs):
        nonlocal called
        called = True

    with pytest.raises(ToolAuthorizationError):
        dispatch_tool("redirect_vessel", {}, {"redirect_vessel": forbidden_handler})

    assert called is False
