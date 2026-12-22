import json
from pathlib import Path

import eval.run_eval as run_eval
from backend.services.sample_db import SAMPLE_DATABASE_PATH


def test_result_comparison_ignores_row_order_and_column_labels():
    generated = {"success": True, "columns": ["generated"], "rows": [[2], [1], [1]]}
    gold = {"success": True, "columns": ["gold"], "rows": [[1], [2], [1]]}

    assert run_eval._same_result(generated, gold) is True


def test_api_error_is_recorded_as_a_failed_evaluation(monkeypatch):
    monkeypatch.setattr(
        run_eval,
        "_request_generation",
        lambda *args: {"success": False, "error": "HTTP 503"},
    )
    item = {
        "id": "test-api-error",
        "difficulty": "hard",
        "question": "Count customers",
        "sql": "SELECT COUNT(*) FROM customers",
    }

    result = run_eval._evaluate_item(item, "http://service", SAMPLE_DATABASE_PATH, "customers", 1.0)

    assert result["correct"] is False
    assert result["validated"] is False
    assert result["api_error"] == "HTTP 503"
    assert result["cache_latency"] is None
    assert result["failure_category"] == "API error"
    assert result["failure_reason"] == "HTTP 503"


def test_failure_report_groups_cases_and_includes_generated_and_gold_sql():
    report = run_eval.render_results([{
        "id": "hard-01",
        "difficulty": "hard",
        "question": "Count customers",
        "gold_sql": "SELECT COUNT(*) FROM customers",
        "sql": "SELECT COUNT(*) FROM orders",
        "correct": False,
        "validated": True,
        "latency": 0.2,
        "cache_latency": None,
        "failure_category": "Wrong result",
        "failure_reason": "Generated result rows did not match the gold result rows.",
    }], 1)

    assert "- **Wrong result:** 1" in report
    assert "Question: Count customers" in report
    assert "SELECT COUNT(*) FROM orders" in report
    assert "SELECT COUNT(*) FROM customers" in report
    assert "Generated result rows did not match" in report


def test_malformed_execution_response_counts_as_failed_case(monkeypatch):
    monkeypatch.setattr(run_eval, "_request_generation", lambda *args: {
        "success": True,
        "data": {"sql": "SELECT COUNT(*) FROM customers"},
        "validation": {"valid": True, "errors": []},
        "execution": {"success": True},
    })
    item = {
        "id": "test-malformed-execution",
        "difficulty": "easy",
        "question": "Count customers",
        "sql": "SELECT COUNT(*) FROM customers",
    }

    result = run_eval._evaluate_item(item, "http://service", SAMPLE_DATABASE_PATH, "customers", 1.0)

    assert result["correct"] is False
    assert result["failure_category"] == "Execution error"


def test_dataset_has_thirty_unique_cases_with_balanced_difficulty():
    dataset_path = Path(__file__).resolve().parents[1] / "eval" / "dataset.json"
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))

    assert len(dataset) == 30
    assert len({item["id"] for item in dataset}) == 30
    assert len({item["question"] for item in dataset}) == 30
    assert {level: sum(item["difficulty"] == level for item in dataset)
            for level in ("easy", "medium", "hard")} == {
                "easy": 10, "medium": 10, "hard": 10,
            }
