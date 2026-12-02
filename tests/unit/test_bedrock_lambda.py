import json

from app.agent import lambda_handler as adapter
from app.agent.lambda_handler import lambda_handler


def event(path, properties):
    return {
        "messageVersion": "1.0",
        "actionGroup": "MaritimeSentinelTools",
        "apiPath": path,
        "httpMethod": "POST",
        "requestBody": {
            "content": {
                "application/json": {
                    "properties": properties,
                }
            }
        },
        "sessionAttributes": {},
        "promptSessionAttributes": {},
    }


def test_rejects_unapproved_action_path():
    result = lambda_handler(event("/read_secrets", []), None)
    assert result["response"]["httpStatusCode"] == 403


def test_rejects_wrong_http_method():
    payload = event("/get_marine_conditions", [
        {"name": "lat", "value": "24.9"},
        {"name": "lon", "value": "67.1"},
    ])
    payload["httpMethod"] = "GET"
    result = lambda_handler(payload, None)
    assert result["response"]["httpStatusCode"] == 403


def test_rejects_missing_coordinate_before_dispatch():
    result = lambda_handler(
        event("/get_marine_conditions", [{"name": "lat", "value": "24.9"}]),
        None,
    )
    assert result["response"]["httpStatusCode"] == 403


def test_bedrock_response_uses_expected_shape(monkeypatch):
    monkeypatch.setitem(
        adapter.TOOL_HANDLERS,
        "compare_locations",
        lambda **kwargs: {"count": len(kwargs["points"]), "comparisons": []},
    )
    result = lambda_handler(event("/compare_locations", [
        {"name": "points", "value": json.dumps([{"lat": 24.9, "lon": 67.1}])}
    ]), None)
    assert result["messageVersion"] == "1.0"
    assert result["response"]["apiPath"] == "/compare_locations"
    assert result["response"]["httpStatusCode"] == 200
    assert "responseBody" in result["response"]
