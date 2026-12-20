import pytest
from backend.models.schemas import GenerateRequest, GenerateResponse


def test_generate_request_valid():
    req = GenerateRequest(question="Get all users", schema="users(id)", dialect="postgresql")
    assert req.question == "Get all users"
    assert req.dialect == "postgresql"


def test_generate_request_missing_question():
    with pytest.raises(ValueError):
        GenerateRequest(question="")


def test_generate_request_question_too_long():
    with pytest.raises(ValueError):
        GenerateRequest(question="a" * 501)


def test_generate_request_schema_too_long():
    with pytest.raises(ValueError):
        GenerateRequest(question="test", schema="a" * 2001)


def test_generate_request_invalid_dialect():
    with pytest.raises(ValueError):
        GenerateRequest(question="test", dialect="invalid")


def test_generate_request_dialect_normalization():
    req = GenerateRequest(question="test", dialect="MYSQL")
    assert req.dialect == "mysql"