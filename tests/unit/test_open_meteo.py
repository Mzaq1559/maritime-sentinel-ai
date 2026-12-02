from datetime import datetime, timedelta, timezone

import pytest

from app.tools.open_meteo import (
    DataUnavailableError,
    _nearest_hour,
    _validate_coordinates,
)


def test_rejects_invalid_coordinates():
    with pytest.raises(ValueError):
        _validate_coordinates(91, 0)
    with pytest.raises(ValueError):
        _validate_coordinates(True, 0)


def test_extracts_values_and_timestamp_from_hourly_payload():
    future = (datetime.now(timezone.utc) + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
    stamp, values, age = _nearest_hour({
        "hourly": {
            "time": [future.isoformat()],
            "wave_height": [1.25],
            "wave_period": [7.0],
            "wave_direction": [210.0],
        }
    }, ("wave_height", "wave_period", "wave_direction"))
    assert stamp.endswith("Z")
    assert values["wave_height"] == 1.25
    assert age == 0


def test_missing_variable_is_unavailable_not_zero():
    with pytest.raises(DataUnavailableError):
        _nearest_hour({"hourly": {"time": ["2026-12-02T00:00"]}}, ("wave_height",))
