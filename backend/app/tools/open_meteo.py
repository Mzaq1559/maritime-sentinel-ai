"""Fixed-endpoint Open-Meteo clients.

Only this module performs outbound HTTP. Callers cannot supply URLs or headers.
Open-Meteo forecast products are labelled forecast/model_estimate, never observations.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

import httpx

MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
SOURCE_MARINE = "Open-Meteo Marine API"
SOURCE_WIND = "Open-Meteo Forecast API"
TIMEOUT_SECONDS = 12.0


class DataUnavailableError(RuntimeError):
    """Raised when upstream data is unavailable or incomplete."""


def _validate_coordinates(lat: float, lon: float) -> None:
    if isinstance(lat, bool) or isinstance(lon, bool):
        raise ValueError("Coordinates must be numeric")
    if not math.isfinite(float(lat)) or not -90 <= float(lat) <= 90:
        raise ValueError("Latitude must be between -90 and 90")
    if not math.isfinite(float(lon)) or not -180 <= float(lon) <= 180:
        raise ValueError("Longitude must be between -180 and 180")


async def _get_json(url: str, params: dict[str, Any]) -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise DataUnavailableError("Upstream marine data source is unavailable") from exc
    if not isinstance(payload, dict) or payload.get("error"):
        raise DataUnavailableError("Upstream data source returned an invalid response")
    return payload


def _nearest_hour(payload: dict[str, Any], variable_names: tuple[str, ...]) -> tuple[str, dict[str, float], float]:
    hourly = payload.get("hourly")
    if not isinstance(hourly, dict):
        raise DataUnavailableError("Hourly forecast data is missing")
    times = hourly.get("time")
    if not isinstance(times, list) or not times:
        raise DataUnavailableError("Forecast timestamps are missing")

    parsed_times: list[datetime] = []
    for raw in times:
        if not isinstance(raw, str):
            raise DataUnavailableError("Forecast timestamp is invalid")
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            parsed_times.append(parsed.astimezone(timezone.utc))
        except ValueError as exc:
            raise DataUnavailableError("Forecast timestamp is invalid") from exc

    now = datetime.now(timezone.utc)
    # Prefer the nearest current/future hour; if the forecast has no future
    # points, use the latest available past point and disclose its age.
    future = [(stamp, idx) for idx, stamp in enumerate(parsed_times) if stamp >= now]
    stamp, index = min(future, key=lambda item: item[0]) if future else max(
        ((stamp, idx) for idx, stamp in enumerate(parsed_times)), key=lambda item: item[0]
    )
    values: dict[str, float] = {}
    for name in variable_names:
        series = hourly.get(name)
        if not isinstance(series, list) or index >= len(series):
            raise DataUnavailableError(f"Required forecast variable is missing: {name}")
        value = series[index]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise DataUnavailableError(f"Forecast variable is unavailable: {name}")
        values[name] = float(value)

    age_minutes = max(0.0, (now - stamp).total_seconds() / 60.0)
    return stamp.isoformat().replace("+00:00", "Z"), values, round(age_minutes, 2)


async def get_marine_conditions(lat: float, lon: float) -> dict[str, Any]:
    _validate_coordinates(lat, lon)
    payload = await _get_json(MARINE_URL, {
        "latitude": lat,
        "longitude": lon,
        "hourly": "wave_height,wave_period,wave_direction",
        "forecast_days": 2,
        "timezone": "UTC",
        "cell_selection": "sea",
    })
    timestamp, values, age = _nearest_hour(
        payload, ("wave_height", "wave_period", "wave_direction")
    )
    units = payload.get("hourly_units") or {}
    return {
        "latitude": lat,
        "longitude": lon,
        "source": SOURCE_MARINE,
        "observed_at": timestamp,
        "data_type": "forecast",
        "age_minutes": age,
        "measurements": {
            "wave_height": {"value": values["wave_height"], "unit": units.get("wave_height", "m")},
            "wave_period": {"value": values["wave_period"], "unit": units.get("wave_period", "s")},
            "wave_direction": {"value": values["wave_direction"], "unit": units.get("wave_direction", "°")},
        },
        "attribution": "Open-Meteo; underlying wave model providers vary by location/model.",
    }


async def get_wind_conditions(lat: float, lon: float) -> dict[str, Any]:
    _validate_coordinates(lat, lon)
    payload = await _get_json(FORECAST_URL, {
        "latitude": lat,
        "longitude": lon,
        "hourly": "wind_speed_10m,wind_direction_10m",
        "forecast_days": 2,
        "timezone": "UTC",
        "wind_speed_unit": "kmh",
    })
    timestamp, values, age = _nearest_hour(
        payload, ("wind_speed_10m", "wind_direction_10m")
    )
    units = payload.get("hourly_units") or {}
    return {
        "latitude": lat,
        "longitude": lon,
        "source": SOURCE_WIND,
        "observed_at": timestamp,
        "data_type": "forecast",
        "age_minutes": age,
        "measurements": {
            "wind_speed": {"value": values["wind_speed_10m"], "unit": units.get("wind_speed_10m", "km/h")},
            "wind_direction": {"value": values["wind_direction_10m"], "unit": units.get("wind_direction_10m", "°")},
        },
        "attribution": "Open-Meteo; weather model provider varies by location/model.",
    }
