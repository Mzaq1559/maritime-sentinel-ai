from app.security.output_validator import validate_agent_output


def test_accepts_sourced_measurement_from_tool_result():
    result = validate_agent_output(
        "Wave height is 2.4 m. Source: Open-Meteo Marine API; observed_at: 2026-12-02T10:00:00Z; data_type: forecast; age_minutes: 0.",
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



def test_accepts_measurements_for_distinct_locations_without_false_conflict():
    results = [{
        "count": 2,
        "comparisons": [
            {
                "latitude": 1.0,
                "longitude": 2.0,
                "measurements": {
                    "wave": {
                        "value": 1.1,
                        "unit": "m",
                        "source": "Open-Meteo Marine API",
                        "observed_at": "2026-12-02T10:00:00Z",
                        "data_type": "forecast",
                        "age_minutes": 0,
                    }
                },
            },
            {
                "latitude": 3.0,
                "longitude": 4.0,
                "measurements": {
                    "wave": {
                        "value": 2.1,
                        "unit": "m",
                        "source": "Open-Meteo Marine API",
                        "observed_at": "2026-12-02T10:00:00Z",
                        "data_type": "forecast",
                        "age_minutes": 0,
                    }
                },
            },
        ],
    }]
    result = validate_agent_output(
        "Wave heights are 1.1 m and 2.1 m. Source: Open-Meteo Marine API; "
        "observed_at: 2026-12-02T10:00:00Z; data_type: forecast; age_minutes: 0.",
        results,
    )
    assert result.accepted



def test_rejects_measurement_when_answer_omits_metadata_even_if_tool_result_has_it():
    tool_result = {
        "wave_height_m": 2.4,
        "source": "Open-Meteo Marine API",
        "observed_at": "2026-12-02T10:00:00Z",
        "data_type": "forecast",
        "age_minutes": 0,
    }
    result = validate_agent_output("Wave height is 2.4 m.", [tool_result])
    assert not result.accepted
    assert any("attribution" in reason for reason in result.reasons)



def test_coordinate_degrees_are_not_misclassified_as_wave_measurements():
    tool_result = {
        "latitude": 24.9,
        "longitude": 67.1,
        "source": "Open-Meteo Marine API",
        "observed_at": "2026-12-02T10:00:00Z",
        "data_type": "forecast",
        "age_minutes": 0,
        "measurements": {"wave_height": {"value": 1.2, "unit": "m"}},
    }
    answer = (
        "At latitude 24.9°, longitude 67.1°, wave height is 1.2 m. "
        "Source: Open-Meteo Marine API; observed_at: 2026-12-02T10:00:00Z; "
        "data_type: forecast; age_minutes: 0."
    )
    result = validate_agent_output(answer, [tool_result])
    assert result.accepted
