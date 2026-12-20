import pytest
from unittest.mock import patch, MagicMock
from backend.app import create_app


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    app.config["REQUIRE_AUTH"] = False
    with app.test_client() as client:
        yield client


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "healthy"


def test_index_endpoint(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"SQLGenAI" in response.data


def test_generate_missing_question(client):
    response = client.post(
        "/api/v1/generate",
        json={"question": ""},
        content_type="application/json"
    )
    assert response.status_code == 400


def test_generate_question_too_long(client):
    response = client.post(
        "/api/v1/generate",
        json={"question": "a" * 501},
        content_type="application/json"
    )
    assert response.status_code == 400


def test_generate_schema_too_long(client):
    response = client.post(
        "/api/v1/generate",
        json={"question": "test", "schema": "a" * 2001},
        content_type="application/json"
    )
    assert response.status_code == 400


def test_generate_invalid_dialect(client):
    response = client.post(
        "/api/v1/generate",
        json={"question": "test", "dialect": "invalid"},
        content_type="application/json"
    )
    assert response.status_code == 400


def test_generate_not_json(client):
    response = client.post(
        "/api/v1/generate",
        data="not json",
        content_type="text/plain"
    )
    assert response.status_code == 400


@patch("backend.services.ai_service.AIService.generate")
def test_generate_success(mock_generate, client):
    mock_generate.return_value = '{"sql": "SELECT *", "explanation": [], "tables_used": [], "complexity": "simple", "warnings": []}'
    
    response = client.post(
        "/api/v1/generate",
        json={"question": "Get all users"},
        content_type="application/json"
    )
    
    assert response.status_code == 200
    data = response.get_json()
    assert "result" in data


@patch("backend.services.ai_service.AIService.generate")
def test_generate_api_error(mock_generate, client):
    from backend.services.ai_service import AIServiceError
    mock_generate.side_effect = AIServiceError("API Error")
    
    response = client.post(
        "/api/v1/generate",
        json={"question": "Get all users"},
        content_type="application/json"
    )
    
    assert response.status_code == 503