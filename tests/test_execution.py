import json
import sqlite3
from contextlib import closing

import pytest

from backend.app import create_app
import backend.services.execution as execution
from backend.services.execution import execute_read_only
from backend.services.sample_db import initialize_sample_database


@pytest.fixture
def sample_database(tmp_path):
    return initialize_sample_database(tmp_path / "sample.db")


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    app.config["REQUIRE_AUTH"] = False
    with app.test_client() as test_client:
        yield test_client


def test_execution_returns_read_only_limited_preview(sample_database):
    result = execute_read_only("SELECT name FROM customers ORDER BY id", "sqlite", sample_database, row_limit=2)
    assert result["success"] is True
    assert result["rows"] == [["Alice Johnson"], ["Bob Smith"]]
    assert result["truncated"] is True


def test_execution_rejects_write_statement(sample_database):
    with pytest.raises(ValueError, match="Only SELECT"):
        execute_read_only("DELETE FROM customers", "sqlite", sample_database)


def test_sqlite_query_only_rejects_write_even_if_validation_allows_it(sample_database, monkeypatch):
    monkeypatch.setattr(execution, "validate_sql", lambda sql, dialect: {"valid": True, "errors": []})
    monkeypatch.setattr(execution, "_read_only_authorizer", lambda *args: sqlite3.SQLITE_OK)

    with pytest.raises(RuntimeError, match="SQLite rejected"):
        execute_read_only("DELETE FROM customers", "sqlite", sample_database)

    with closing(sqlite3.connect(sample_database)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 5


def test_execution_enforces_timeout_with_infinite_recursive_query(sample_database):
    query = (
        "WITH RECURSIVE numbers(value) AS (SELECT 1 UNION ALL "
        "SELECT value + 1 FROM numbers) "
        "SELECT SUM(value) FROM numbers"
    )

    with pytest.raises(RuntimeError, match="execution timeout"):
        execute_read_only(query, "sqlite", sample_database, timeout_seconds=0.2)


def test_execution_endpoint_retries_after_sql_execution_error(client, sample_database, monkeypatch):
    import backend.routes.generate as route

    responses = iter([
        json.dumps({"sql": "SELECT * FROM missing_table"}),
        json.dumps({"sql": "SELECT name FROM customers ORDER BY id LIMIT 1"}),
    ])
    prompts = []

    class FakeAIService:
        def generate(self, prompt):
            prompts.append(prompt)
            return next(responses)

    monkeypatch.setattr(route, "AIService", FakeAIService)
    monkeypatch.setattr(route, "ensure_sample_database", lambda: sample_database)
    response = client.post("/api/v1/generate", json={
        "question": "Get a customer",
        "dialect": "sqlite",
        "execute": True,
    })

    data = response.get_json()
    assert response.status_code == 200
    assert data["validation"] == {"valid": True, "errors": []}
    assert data["execution"]["rows"] == [["Alice Johnson"]]
    assert len(prompts) == 2
    assert "SQLite rejected the query" in prompts[1]


def test_generation_retries_after_validation_error(client, monkeypatch):
    import backend.routes.generate as route

    responses = iter([
        json.dumps({"sql": "DROP TABLE customers"}),
        json.dumps({"sql": "SELECT 1"}),
    ])
    prompts = []

    class FakeAIService:
        def generate(self, prompt):
            prompts.append(prompt)
            return next(responses)

    monkeypatch.setattr(route, "AIService", FakeAIService)
    response = client.post("/api/v1/generate", json={"question": "Count customers"})

    data = response.get_json()
    assert response.status_code == 200
    assert data["validation"] == {"valid": True, "errors": []}
    assert len(prompts) == 2
    assert "SQL validation failed" in prompts[1]


def test_execution_flag_must_be_boolean(client):
    response = client.post("/api/v1/generate", json={"question": "List customers", "execute": "yes"})
    assert response.status_code == 400
