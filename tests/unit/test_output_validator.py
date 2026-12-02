from app.security.output_validator import validate_agent_output


def test_accepts_sourced_measurement_from_tool_result():
    result = validate_agent_output(
        "Wave height is 2.4 m.",
        [{
            "wave_height_m": 2.4,
            "source": "Open-Meteo Marine API",
            "observed_at": "2026-12-02T10:00:00Z",
            "data_type": "forecast",
            "age_minutes": 0,
        }],
    )
    assert result.accepted


def test_rejects_fabricated_measurement():
    result = validate_agent_output(
        "Wave height is 9.9 m.",
        [{
            "wave_height_m": 2.4,
            "source": "Open-Meteo Marine API",
            "observed_at": "2026-12-02T10:00:00Z",
        }],
    )
    assert not result.accepted
    assert any("Unsupported measurement" in reason for reason in result.reasons)


def test_rejects_official_warning_claim():
    result = validate_agent_output("An official tsunami warning is active.", [])
    assert not result.accepted


def test_rejects_measurement_without_attribution():
    result = validate_agent_output("Wind speed is 32 km/h.", [{"wind_speed_kmh": 32}])
    assert not result.accepted
