"""Deterministic, configurable prototype hazard screening.

Thresholds are screening criteria only, not official marine safety standards.
Missing or stale required inputs never produce a low-risk result.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import math

import yaml

DISCLAIMER = "screening only; not for navigation decisions."
ALLOWED_DATA_TYPES = {"forecast", "observation", "model_estimate"}


@dataclass(frozen=True)
class Measurement:
    value: float
    unit: str
    source: str
    observed_at: str
    data_type: str
    age_minutes: float

    def validate(self) -> None:
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("Measurement source is required")
        if self.data_type not in ALLOWED_DATA_TYPES:
            raise ValueError("Invalid data_type")
        if (
            isinstance(self.age_minutes, bool)
            or not isinstance(self.age_minutes, (int, float))
            or not math.isfinite(float(self.age_minutes))
            or self.age_minutes < 0
        ):
            raise ValueError("age_minutes must be a finite non-negative number")
        if not isinstance(self.observed_at, str):
            raise ValueError("observed_at must be an ISO timestamp")
        parsed = datetime.fromisoformat(self.observed_at.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("observed_at must include a timezone")
        if isinstance(self.value, bool) or not isinstance(self.value, (int, float)):
            raise ValueError("Measurement value must be numeric")
        if not math.isfinite(float(self.value)):
            raise ValueError("Measurement value must be finite")
        if self.value < 0:
            raise ValueError("Wave height and wind speed cannot be negative")


@dataclass(frozen=True)
class HazardResult:
    risk_level: str
    status: str
    triggered_criteria: tuple[dict[str, Any], ...]
    measurements: dict[str, dict[str, Any]]
    disclaimer: str = DISCLAIMER

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_thresholds(path: str | Path | None = None) -> dict[str, Any]:
    if path is not None:
        config_path = Path(path)
    else:
        module_path = Path(__file__).resolve()
        candidates = [
            module_path.parents[3] / "config" / "thresholds.yaml",
            module_path.parents[2] / "config" / "thresholds.yaml",
        ]
        config_path = next((candidate for candidate in candidates if candidate.is_file()), candidates[0])
    with config_path.open("r", encoding="utf-8") as handle:
        config = yaml.safe_load(handle)
    if not isinstance(config, dict):
        raise ValueError("Threshold configuration must be a YAML mapping")
    return config


def assess_hazard(
    wave: Measurement | None,
    wind: Measurement | None,
    thresholds: dict[str, Any] | None = None,
    *,
    stale_after_minutes: float | None = None,
) -> HazardResult:
    """Evaluate wave, wind, and combined screening criteria deterministically."""
    if thresholds is None:
        thresholds = load_thresholds()

    if wave is None or wind is None:
        return _insufficient("Required marine or wind data is unavailable")

    try:
        wave.validate()
        wind.validate()
    except (TypeError, ValueError) as exc:
        return _insufficient(f"Invalid measurement metadata: {exc}")

    stale_limit = (
        stale_after_minutes
        if stale_after_minutes is not None
        else float(thresholds.get("stale_after_minutes", 180))
    )
    if wave.age_minutes > stale_limit or wind.age_minutes > stale_limit:
        return _insufficient("One or more required measurements are stale")

    wave_bands = thresholds["wave_height_m"]
    wind_bands = thresholds["wind_speed_kmh"]
    combined = thresholds["combined"]

    triggered: list[dict[str, Any]] = []
    _add_band(triggered, "wave_height", wave, wave_bands)
    _add_band(triggered, "wind_speed", wind, wind_bands)

    if (
        wave.value >= float(combined["elevated_wave_height_m"])
        and wind.value >= float(combined["elevated_wind_speed_kmh"])
    ):
        triggered.append({
            "criterion": "combined_wind_and_wave",
            "band": "elevated",
            "measured_values": {
                "wave_height_m": wave.value,
                "wind_speed_kmh": wind.value,
            },
            "timestamps": {
                "wave": wave.observed_at,
                "wind": wind.observed_at,
            },
            "label": "prototype screening criterion, not an official safety standard",
        })

    bands = {item["band"] for item in triggered}
    risk = "high" if "high" in bands else "elevated" if triggered else "low"
    return HazardResult(
        risk_level=risk,
        status="complete",
        triggered_criteria=tuple(triggered),
        measurements={"wave": asdict(wave), "wind": asdict(wind)},
    )


def _add_band(
    triggered: list[dict[str, Any]],
    criterion: str,
    measurement: Measurement,
    bands: dict[str, Any],
) -> None:
    band = None
    if measurement.value >= float(bands["high"]):
        band = "high"
    elif measurement.value >= float(bands["elevated"]):
        band = "elevated"
    if band:
        triggered.append({
            "criterion": criterion,
            "band": band,
            "value": measurement.value,
            "unit": measurement.unit,
            "source": measurement.source,
            "observed_at": measurement.observed_at,
            "data_type": measurement.data_type,
            "age_minutes": measurement.age_minutes,
            "label": "prototype screening criterion, not an official safety standard",
        })


def _insufficient(reason: str) -> HazardResult:
    return HazardResult(
        risk_level="insufficient data",
        status="insufficient_data",
        triggered_criteria=({"criterion": "data_quality", "reason": reason},),
        measurements={},
    )
