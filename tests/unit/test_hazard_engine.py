from app.hazard.engine import Measurement, assess_hazard

THRESHOLDS = {
    "wave_height_m": {"elevated": 2.0, "high": 3.0},
    "wind_speed_kmh": {"elevated": 30.0, "high": 45.0},
    "combined": {"elevated_wave_height_m": 1.5, "elevated_wind_speed_kmh": 35.0},
    "stale_after_minutes": 180,
}


def reading(value, unit, age=10):
    return Measurement(
        value=value,
        unit=unit,
        source="Open-Meteo (test fixture)",
        observed_at="2026-12-02T10:00:00Z",
        data_type="forecast",
        age_minutes=age,
    )


def test_values_below_thresholds_are_low_screening_risk():
    result = assess_hazard(reading(1.99, "m"), reading(29.99, "km/h"), THRESHOLDS)
    assert result.risk_level == "low"
    assert result.status == "complete"
    assert result.triggered_criteria == ()


def test_wave_elevated_boundary_is_inclusive():
    result = assess_hazard(reading(2.0, "m"), reading(10, "km/h"), THRESHOLDS)
    assert result.risk_level == "elevated"
    assert result.triggered_criteria[0]["criterion"] == "wave_height"


def test_wind_high_boundary_is_inclusive():
    result = assess_hazard(reading(0.5, "m"), reading(45.0, "km/h"), THRESHOLDS)
    assert result.risk_level == "high"


def test_combined_rule_triggers_at_both_boundaries():
    result = assess_hazard(reading(1.5, "m"), reading(35.0, "km/h"), THRESHOLDS)
    assert any(x["criterion"] == "combined_wind_and_wave" for x in result.triggered_criteria)
    assert result.risk_level == "elevated"


def test_missing_data_is_never_low_risk():
    result = assess_hazard(None, reading(10, "km/h"), THRESHOLDS)
    assert result.risk_level == "insufficient data"
    assert result.status == "insufficient_data"


def test_stale_data_is_insufficient_not_low_risk():
    result = assess_hazard(reading(0.2, "m", age=4320), reading(10, "km/h"), THRESHOLDS)
    assert result.risk_level == "insufficient data"


def test_result_has_fixed_disclaimer():
    result = assess_hazard(reading(0.2, "m"), reading(10, "km/h"), THRESHOLDS)
    assert result.disclaimer == "screening only; not for navigation decisions."
