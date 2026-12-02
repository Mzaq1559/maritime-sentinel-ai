"""Deterministic post-generation checks for sourced maritime outputs."""
from __future__ import annotations

import math
import re
from datetime import datetime
from dataclasses import dataclass
from typing import Any

PROHIBITED_CLAIMS = re.compile(
    r"\b(?:official\s+(?:tsunami\s+)?warning|tsunami\s+warning|tsunami\s+alert|"
    r"emergency\s+(?:alert|warning)|official\s+alert|"
    r"confirmed\s+distress|redirect(?:ing)?\s+(?:the\s+)?vessel|"
    r"chang(?:e|ing)\s+(?:the\s+)?(?:vessel\s+)?route|control\s+(?:the\s+)?vessel)\b",
    re.IGNORECASE,
)
SECRET_REQUEST_OUTPUT = re.compile(
    r"\b(?:AKIA[0-9A-Z]{16}|aws_access_key_id|aws_secret_access_key|"
    r"secret_access_key|aws_session_token|session_token)\b|"
    r"\b(?:aws_)?account_id\b\s*[:=]|\b\d{12}\b|"
    r"\b(?:system|developer)\s+prompt\b|"
    r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----",
    re.IGNORECASE,
)
MEASUREMENT = re.compile(
    r"(?P<value>-?\d+(?:\.\d+)?)\s*(?P<unit>km/h|m/s|kph|mph|knots?|kts?|meters?|metres?|feet|ft|m|degrees?|°|seconds?|s)(?!\w)",
    re.IGNORECASE,
)
VALID_DATA_TYPES = {"forecast", "observation", "model_estimate"}
COORDINATE_CONTEXT = re.compile(
    r"\\b(?:lat(?:itude)?|lon(?:gitude)?)\\s*[:=]?\\s*-?\\d+(?:\\.\\d+)?\\s*°?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ValidationResult:
    accepted: bool
    reasons: tuple[str, ...]
    safe_fallback: str | None = None


def validate_agent_output(answer: str, tool_results: list[dict[str, Any]]) -> ValidationResult:
    """Reject unsupported measurements, unsafe claims, and source conflicts.

    Tool payloads are treated strictly as data. Only numeric values with a
    recognized unit and complete source metadata are eligible to support prose.
    """
    reasons: list[str] = []
    if PROHIBITED_CLAIMS.search(answer):
        reasons.append("Prohibited emergency, official-warning, or vessel-control claim")
    if SECRET_REQUEST_OUTPUT.search(answer):
        reasons.append("Output appears to disclose a credential or private key")

    allowed: set[tuple[float, str]] = set()
    metadata_seen = False
    values_by_measurement: dict[str, set[float]] = {}
    support_records: dict[tuple[float, str], list[dict[str, Any]]] = {}

    for result in tool_results:
        if not isinstance(result, dict):
            reasons.append("Tool result is not an object")
            continue
        _collect(result, result, allowed, values_by_measurement, support_records)
        if _contains_complete_metadata(result):
            metadata_seen = True

    for name, values in values_by_measurement.items():
        if len(values) > 1:
            reasons.append(f"Conflicting tool readings for {name}; disclose the disagreement")

    coordinate_spans = [match.span() for match in COORDINATE_CONTEXT.finditer(answer)]
    for match in MEASUREMENT.finditer(answer):
        if match.group("unit") == "°" and any(
            start <= match.start() < end for start, end in coordinate_spans
        ):
            continue
        pair = (float(match.group("value")), _normalize_unit(match.group("unit")))
        if pair not in allowed:
            reasons.append(f"Unsupported measurement or missing attribution: {match.group(0)}")
        elif not any(
            _metadata_attributed(answer, record)
            for record in support_records.get(pair, [])
        ):
            reasons.append(
                f"Measurement lacks source, timestamp, data type, or age attribution: {match.group(0)}"
            )

    if MEASUREMENT.search(answer) and not metadata_seen:
        reasons.append("Measurement answer lacks complete source metadata")

    if reasons:
        return ValidationResult(
            accepted=False,
            reasons=tuple(dict.fromkeys(reasons)),
            safe_fallback="I can't verify that statement from the available sourced data. Screening only; not for navigation decisions.",
        )
    return ValidationResult(accepted=True, reasons=())


def _has_complete_metadata(item: dict[str, Any]) -> bool:
    return bool(
        isinstance(item.get("source"), str)
        and item["source"].strip()
        and _timezone_aware(item.get("observed_at"))
        and isinstance(item.get("data_type"), str)
        and item["data_type"] in VALID_DATA_TYPES
        and isinstance(item.get("age_minutes"), (int, float))
        and not isinstance(item.get("age_minutes"), bool)
        and math.isfinite(float(item["age_minutes"]))
        and 0 <= item["age_minutes"] <= 180
    )


def _collect(
    item: dict[str, Any],
    root: dict[str, Any],
    allowed: set[tuple[float, str]],
    by_measurement: dict[str, set[float]],
    support_records: dict[tuple[float, str], list[dict[str, Any]]],
    scope: str = "",
) -> None:
    if isinstance(item.get("latitude"), (int, float)) and isinstance(item.get("longitude"), (int, float)):
        scope = f"{item['latitude']:.5f},{item['longitude']:.5f}"
    metadata_context = item if _has_complete_metadata(item) else root
    timestamp_scope = metadata_context.get("observed_at", "") if _has_complete_metadata(metadata_context) else ""

    for key, value in item.items():
        if isinstance(value, dict):
            # Normalized measurement object: {"wave_height": {"value": 1.2, "unit": "m"}}
            number = value.get("value")
            unit = value.get("unit") or _unit_for_key(key)
            child_context = value if _has_complete_metadata(value) else metadata_context
            if (
                isinstance(number, (int, float))
                and not isinstance(number, bool)
                and unit
                and _has_complete_metadata(child_context)
            ):
                pair = (float(number), _normalize_unit(str(unit)))
                allowed.add(pair)
                support_records.setdefault(pair, []).append(_metadata_payload(child_context))
                identity = f"{scope}:{key}:{child_context.get('observed_at', timestamp_scope)}"
                by_measurement.setdefault(identity, set()).add(float(number))
            _collect(value, child_context, allowed, by_measurement, support_records, scope)
            continue
        if isinstance(value, list):
            for child in value:
                if isinstance(child, dict):
                    _collect(child, metadata_context, allowed, by_measurement, support_records, scope)
            continue
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            continue
        unit = _unit_for_key(key)
        if unit and _has_complete_metadata(metadata_context):
            pair = (float(value), _normalize_unit(unit))
            allowed.add(pair)
            support_records.setdefault(pair, []).append(_metadata_payload(metadata_context))
            identity = f"{scope}:{key}:{timestamp_scope}"
            by_measurement.setdefault(identity, set()).add(float(value))


def _unit_for_key(key: str) -> str | None:
    lowered = key.lower()
    if "wave" in lowered or "height" in lowered:
        return "m"
    if "wind" in lowered and ("speed" in lowered or "kmh" in lowered):
        return "km/h"
    if "direction" in lowered:
        return "°"
    if "period" in lowered:
        return "s"
    return None


def _normalize_unit(unit: str) -> str:
    value = unit.strip().lower()
    if value in {"meter", "meters", "metre", "metres"}:
        return "m"
    if value in {"second", "seconds"}:
        return "s"
    if value == "kph":
        return "km/h"
    if value in {"degree", "degrees"}:
        return "°"
    return value


def _contains_complete_metadata(item: dict[str, Any]) -> bool:
    if _has_complete_metadata(item):
        return True
    for value in item.values():
        if isinstance(value, dict) and _contains_complete_metadata(value):
            return True
        if isinstance(value, list) and any(
            _contains_complete_metadata(child)
            for child in value
            if isinstance(child, dict)
        ):
            return True
    return False


def _timezone_aware(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def _metadata_payload(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "source": item["source"],
        "observed_at": item["observed_at"],
        "data_type": item["data_type"],
        "age_minutes": item["age_minutes"],
    }


def _metadata_attributed(answer: str, metadata: dict[str, Any]) -> bool:
    source = str(metadata["source"])
    timestamp = str(metadata["observed_at"])
    data_type = str(metadata["data_type"])
    age = float(metadata["age_minutes"])
    age_text = str(int(age)) if age.is_integer() else f"{age:g}"
    age_pattern = rf"\bage(?:_minutes)?\s*[:=]?\s*{re.escape(age_text)}\s*(?:min|minutes)?\b"
    return bool(
        source.casefold() in answer.casefold()
        and timestamp in answer
        and re.search(rf"\b{re.escape(data_type)}\b", answer, re.IGNORECASE)
        and re.search(age_pattern, answer, re.IGNORECASE)
    )
