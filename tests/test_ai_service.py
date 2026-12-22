from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import backend.services.ai_service as ai_service


@pytest.fixture(autouse=True)
def reset_ai_service():
    original_instance = ai_service.AIService._instance
    original_client = ai_service.AIService._client
    ai_service.AIService._instance = None
    ai_service.AIService._client = None
    yield
    ai_service.AIService._instance = original_instance
    ai_service.AIService._client = original_client


def _mock_client(monkeypatch, response=None, error=None):
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        if error:
            raise error
        return response

    client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=create
            )
        )
    )
    groq = MagicMock(return_value=client)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(ai_service, "Groq", groq)
    return client, calls


def test_ai_service_uses_configured_model_and_returns_content(monkeypatch):
    response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="SELECT 1"))])
    _, calls = _mock_client(monkeypatch, response=response)
    monkeypatch.setenv("GROQ_MODEL", "test-model")

    result = ai_service.AIService().generate("prompt")

    assert result == "SELECT 1"
    assert calls[0]["model"] == "test-model"
    assert calls[0]["messages"][0]["role"] == "system"
    assert "untrusted data" in calls[0]["messages"][0]["content"]


def test_ai_service_requires_api_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(ai_service.AIServiceError, match="GROQ_API_KEY"):
        ai_service.AIService()


@pytest.mark.parametrize(
    ("exception_name", "message"),
    [
        ("RateLimitError", "Rate limit exceeded"),
        ("APIError", "Groq API request failed"),
        (None, "Failed to generate response"),
    ],
)
def test_ai_service_maps_provider_errors(monkeypatch, exception_name, message):
    error_type = type("ProviderFailure", (Exception,), {})
    if exception_name:
        monkeypatch.setattr(ai_service, exception_name, error_type)
    _mock_client(monkeypatch, error=error_type("provider failure"))

    with pytest.raises(ai_service.AIServiceError, match=message):
        ai_service.AIService().generate("prompt")
