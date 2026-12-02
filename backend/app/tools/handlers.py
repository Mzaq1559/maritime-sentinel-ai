"""The four and only four approved agent tool handlers."""
from __future__ import annotations

import asyncio
from typing import Any

from app.hazard.engine import Measurement, assess_hazard as run_hazard
from app.tools.open_meteo import get_marine_conditions, get_wind_conditions


def _measurement(value: dict[str, Any], key: str, unit: str) -> Measurement:
    item = value["measurements"][key]
    return Measurement(
        value=float(item["value"]),
        unit=str(item.get("unit", unit)),
        source=str(value["source"]),
        observed_at=str(value["observed_at"]),
        data_type=str(value["data_type"]),
        age_minutes=float(value["age_minutes"]),
    )


async def assess_hazard(lat: float, lon: float) -> dict[str, Any]:
    marine, wind = await asyncio.gather(
        get_marine_conditions(lat, lon),
        get_wind_conditions(lat, lon),
        return_exceptions=True,
    )
    if isinstance(marine, Exception) or isinstance(wind, Exception):
        result = run_hazard(None, None)
        result_dict = result.to_dict()
        result_dict.update({"latitude": lat, "longitude": lon})
        result_dict["data_errors"] = {
            "marine": str(marine) if isinstance(marine, Exception) else None,
            "wind": str(wind) if isinstance(wind, Exception) else None,
        }
        return result_dict

    wave = _measurement(marine, "wave_height", "m")
    wind_speed = _measurement(wind, "wind_speed", "km/h")
    result = run_hazard(wave, wind_speed).to_dict()
    result.update({"latitude": lat, "longitude": lon})
    return result


async def compare_locations(points: list[dict[str, float]]) -> dict[str, Any]:
    async def one(point: dict[str, float]) -> dict[str, Any]:
        lat, lon = point["lat"], point["lon"]
        result = await assess_hazard(lat, lon)
        return {"latitude": lat, "longitude": lon, **result}

    results = await asyncio.gather(*(one(point) for point in points), return_exceptions=True)
    comparisons = []
    for point, result in zip(points, results, strict=True):
        if isinstance(result, Exception):
            comparisons.append({
                "latitude": point["lat"],
                "longitude": point["lon"],
                "risk_level": "insufficient data",
                "status": "insufficient_data",
                "error": "Data retrieval failed",
            })
        else:
            comparisons.append(result)
    return {"count": len(comparisons), "comparisons": comparisons}


TOOL_HANDLERS = {
    "get_marine_conditions": get_marine_conditions,
    "get_wind_conditions": get_wind_conditions,
    "assess_hazard": assess_hazard,
    "compare_locations": compare_locations,
}
