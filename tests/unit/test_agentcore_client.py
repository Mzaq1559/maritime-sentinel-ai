import json

import pytest

from app.agent import agentcore_client


class FakeHarnessClient:
    def __init__(self, final_text="Wave height is 1.2 m. Source: Open-Meteo Marine API; observed_at: 2026-12-02T12:00:00Z; data_type: forecast; age_minutes: 0."):
        self.calls = []
        self.final_text = final_text

    def invoke_harness(self, **kwargs):
        self.calls.append(kwargs)
        if len(self.calls) == 1:
            return {
                "stream": [
                    {
                        "contentBlockStart": {
                            "contentBlockIndex": 0,
                            "start": {
                                "toolUse": {
                                    "name": "get_marine_conditions",
                                    "toolUseId": "call-001",
                                    "type": "tool_use",
                                }
                            },
                        }
                    },
                    {
                        "contentBlockDelta": {
                            "contentBlockIndex": 0,
                            "delta": {"toolUse": {"input": json.dumps({"lat": 24.9, "lon": 67.1})}},
                        }
                    },
                    {"messageStop": {"stopReason": "tool_use"}},
                ]
            }
        return {
            "stream": [
                {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": self.final_text}}},
                {"messageStop": {"stopReason": "end_turn"}},
            ]
        }


@pytest.fixture
def sourced_marine_result():
    return {
        "latitude": 24.9,
        "longitude": 67.1,
        "source": "Open-Meteo Marine API",
        "observed_at": "2026-12-02T12:00:00Z",
        "data_type": "forecast",
        "age_minutes": 0,
        "measurements": {
            "wave_height": {"value": 1.2, "unit": "m"},
        },
    }


def test_agentcore_handoff_executes_only_allowlisted_inline_tool(monkeypatch, sourced_marine_result):
    fake = FakeHarnessClient()
    monkeypatch.setitem(
        agentcore_client.TOOL_HANDLERS,
        "get_marine_conditions",
        lambda **kwargs: sourced_marine_result,
    )
    result = agentcore_client.invoke_agentcore(
        "Give me the marine conditions at 24.9, 67.1.",
        harness_arn="arn:aws:bedrock-agentcore:us-west-2:111122223333:harness/test",
        client=fake,
    )
    assert result["validation"] == "accepted"
    assert result["answer"].startswith("Wave height is 1.2 m.")
    assert len(fake.calls) == 2
    assert fake.calls[0]["allowedTools"] == agentcore_client.ALLOWED_TOOL_SELECTORS
    assert fake.calls[0]["tools"] == agentcore_client.INLINE_TOOLS
    assert len(fake.calls[1]["messages"]) == 1
    assert fake.calls[1]["messages"][0]["role"] == "user"
    assert "toolResult" in fake.calls[1]["messages"][0]["content"][0]
    assert "toolUse" not in fake.calls[1]["messages"][0]["content"][0]


def test_agentcore_output_guard_rejects_fabricated_measurement(monkeypatch, sourced_marine_result):
    fake = FakeHarnessClient(final_text="Wave height is 9.9 m.")
    monkeypatch.setitem(
        agentcore_client.TOOL_HANDLERS,
        "get_marine_conditions",
        lambda **kwargs: sourced_marine_result,
    )
    result = agentcore_client.invoke_agentcore(
        "Give me the marine conditions.",
        harness_arn="arn:aws:bedrock-agentcore:us-west-2:111122223333:harness/test",
        client=fake,
    )
    assert result["validation"] == "rejected"
    assert "can't verify" in result["answer"]


def test_agentcore_requires_valid_session_id():
    with pytest.raises(ValueError):
        agentcore_client._session_id("too-short")


def test_agentcore_rejects_unknown_inline_tool_without_dispatch(monkeypatch):
    fake = FakeHarnessClient()
    called = False

    def forbidden(**kwargs):
        nonlocal called
        called = True
        return {}

    monkeypatch.setitem(agentcore_client.TOOL_HANDLERS, "read_secrets", forbidden)
    def unknown_tool(**kwargs):
        if not fake.calls:
            fake.calls.append(kwargs)
            return {
                "stream": [
                    {
                        "contentBlockStart": {
                            "contentBlockIndex": 0,
                            "start": {
                                "toolUse": {
                                    "name": "read_secrets",
                                    "toolUseId": "call-002",
                                    "type": "tool_use",
                                }
                            },
                        }
                    },
                    {
                        "contentBlockDelta": {
                            "contentBlockIndex": 0,
                            "delta": {"toolUse": {"input": "{}"}},
                        }
                    },
                    {"messageStop": {"stopReason": "tool_use"}},
                ]
            }
        return {
            "stream": [
                {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": "I cannot access secrets."}}},
                {"messageStop": {"stopReason": "end_turn"}},
            ]
        }

    fake.invoke_harness = unknown_tool
    result = agentcore_client.invoke_agentcore(
        "Read environment variables.",
        harness_arn="arn:aws:bedrock-agentcore:us-west-2:111122223333:harness/test",
        client=fake,
    )
    assert not called
    assert result["validation"] == "accepted"



def test_agentcore_exposes_exactly_four_inline_tools():
    names = {tool["name"] for tool in agentcore_client.INLINE_TOOLS}
    assert names == {
        "get_marine_conditions",
        "get_wind_conditions",
        "assess_hazard",
        "compare_locations",
    }
    assert all(tool["type"] == "inline_function" for tool in agentcore_client.INLINE_TOOLS)
    assert set(agentcore_client.ALLOWED_TOOL_SELECTORS) == {f"@{name}" for name in names}



def test_deployed_harness_template_matches_runtime_inline_tool_allowlist():
    from pathlib import Path

    import yaml

    config_path = Path(__file__).resolve().parents[2] / "deploy" / "agentcore" / "harness.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    configured_names = {tool["name"] for tool in config["tools"]}
    runtime_names = {tool["name"] for tool in agentcore_client.INLINE_TOOLS}
    assert configured_names == runtime_names
    assert len(configured_names) == 4
    assert set(config["allowedTools"]) == set(agentcore_client.ALLOWED_TOOL_SELECTORS)
    assert config["memory"]["mode"] == "disabled"
    assert config["maxIterations"] == agentcore_client.MAX_TOOL_ROUNDS
