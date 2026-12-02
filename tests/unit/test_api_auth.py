import pytest
from fastapi import HTTPException

from app.api.main import require_api_token


def test_api_auth_fails_closed_when_token_is_not_configured(monkeypatch):
    monkeypatch.delenv("APP_API_TOKEN", raising=False)
    with pytest.raises(HTTPException) as exc:
        require_api_token("anything")
    assert exc.value.status_code == 503


def test_api_auth_rejects_wrong_token(monkeypatch):
    monkeypatch.setenv("APP_API_TOKEN", "expected-secret")
    with pytest.raises(HTTPException) as exc:
        require_api_token("wrong-secret")
    assert exc.value.status_code == 401


def test_api_auth_accepts_matching_token(monkeypatch):
    monkeypatch.setenv("APP_API_TOKEN", "expected-secret")
    assert require_api_token("expected-secret") is None
