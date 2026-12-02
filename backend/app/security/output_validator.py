"""Deterministic post-generation checks for agent responses."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

PROHIBITED_CLAIMS = re.compile(
    r"\b(official\s+(?:tsunami\s+)?warning|emergency\s+alert|"
    r"confirmed\s+distress|redirect(?:ing)?\s+the\s+vessel)\b",
    re.IGNORECASE,
)
MEASUREMENT = re.compile(
    r"(?P<value>-?\d+(?:\.\d+)?)\s*(?P<unit>m|meters?|km/h|kph|°|degrees?)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ValidationResult:
    accepted: bool
    reasons: tuple[str, ...]
    safe_fallback: str | None = None


def validate_agent_output(answer: str, tool_results: list[dict[str, Any]]) -> ValidationResult:
    """Reject unsupported measurement claims and prohibited emergency language.

    The caller must pass only tool results that already passed schema and source
    metadata validation. This is a deterministic guard, not a substitute for
    the Bedrock Guardrail or IAM controls.
    """
    reasons: list[str] = []
    if PROHIBITED_CLAIMS.search(answer):
        reasons.append("Prohibited emergency, official-warning, or vessel-control claim")

    allowed_values: set[tuple[float, str]] = set()
    has_attributed_measurement = False
    for result in tool_results:
        if not isinstance(result, dict):
            continue
        if result.get("source") and result.get("observed_at"):
            has_attributed_measurement = True
        for key, value in result.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                unit = _unit_for_key(key, result)
                if unit:
                    allowed_values.add((float(value), unit.lower()))

    for match in MEASUREMENT.finditer(answer):
        value = float(match.group("value"))
        unit = _normalize_unit(match.group("unit"))
        if (value, unit) not in allowed_values:
            reasons.append(f"Unsupported measurement in answer: {match.group(0)}")

    if MEASUREMENT.search(answer) and not has_attributed_measurement:
        reasons.append("Measurement answer lacks a sourced, timestamped tool result")

    if reasons:
        return ValidationResult(
            accepted=False,
            reasons=tuple(dict.fromkeys(reasons)),
            safe_fallback="I can't verify that statement from the available sourced data.",
        )
    return ValidationResult(accepted=True, reasons=())


def _unit_for_key(key: str, result: dict[str, Any]) -> str | None:
    lowered = key.lower()
    if "wave" in lowered or "height" in lowered:
        return "m"
    if "wind" in lowered and ("speed" in lowered or "kmh" in lowered):
        return "km/h"
    if "direction" in lowered:
        return "°"
    return None


def _normalize_unit(unit: str) -> str:
    value = unit.lower()
    if value in {"meter", "meters"}:
        return "m"
    if value in {"kph"}:
        return "km/h"
    if value in {"degree", "degrees"}:
        return "°"
    return value
