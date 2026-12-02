from unittest.mock import AsyncMock

import pytest

from app.tools import handlers


@pytest.mark.asyncio
async def test_assess_hazard_returns_insufficient_data_if_source_fails(monkeypatch):
    monkeypatch.setattr(handlers, "get_marine_conditions", AsyncMock(side_effect=RuntimeError("offline")))
    monkeypatch.setattr(handlers, "get_wind_conditions", AsyncMock(return_value={}))
    result = await handlers.assess_hazard(1.0, 2.0)
    assert result["status"] == "insufficient_data"
    assert result["risk_level"] == "insufficient data"


@pytest.mark.asyncio
async def test_compare_locations_caps_are_checked_by_router():
    from app.security.tool_router import authorize_tool, ToolAuthorizationError

    with pytest.raises(ToolAuthorizationError):
        authorize_tool("compare_locations", {"points": [{"lat": 0, "lon": 0}] * 6})
