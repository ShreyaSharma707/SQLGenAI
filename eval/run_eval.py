import argparse
import json
import os
import sqlite3
import time
import urllib.error
import urllib.request
from collections import Counter
from contextlib import closing
from pathlib import Path

from backend.services.execution import execute_read_only
from backend.services.sample_db import SAMPLE_DATABASE_PATH, initialize_sample_database


ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = ROOT / "eval" / "dataset.json"
RESULTS_PATH = ROOT / "eval" / "results.md"


def _request_generation(url: str, question: str, schema: str, timeout: float) -> dict:
    headers = {"Content-Type": "application/json"}
    api_key = os.getenv("API_KEY")
    if api_key:
        headers["X-API-Key"] = api_key
    request = urllib.request.Request(
        url.rstrip("/") + "/api/v1/generate",
        data=json.dumps({
            "question": question,
            "schema": schema,
            "dialect": "sqlite",
            "execute": True,
        }).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("Generation endpoint returned a non-object JSON response")
            return payload
    except urllib.error.HTTPError as error:
        return {
            "success": False,
            "error": f"Generation endpoint returned HTTP {error.code}",
        }
    except urllib.error.URLError as error:
        return {"success": False, "error": f"Could not reach the generation endpoint: {error.reason}"}
    except TimeoutError:
        return {"success": False, "error": f"Generation endpoint timed out after {timeout:g} seconds"}
    except (json.JSONDecodeError, ValueError) as error:
        return {"success": False, "error": f"Invalid endpoint response: {error}"}


def _normalize_value(value):
    if isinstance(value, float):
        return round(value, 8)
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex()
    return value


def _same_result(generated: dict, gold: dict) -> bool:
    if not generated.get("success") or not gold.get("success"):
        return False
    generated_result_rows = generated.get("rows")
    gold_result_rows = gold.get("rows")
    if not isinstance(generated_result_rows, list) or not isinstance(gold_result_rows, list):
        return False
    generated_rows = Counter(tuple(_normalize_value(value) for value in row) for row in generated_result_rows)
    gold_rows = Counter(tuple(_normalize_value(value) for value in row) for row in gold_result_rows)
    return generated_rows == gold_rows


def _failure_details(response: dict, validation: dict, execution: dict, correct: bool):
    if not response.get("success"):
        return "API error", response.get("error") or response.get("details") or "Generation request failed."
    if not validation.get("valid"):
        errors = validation.get("errors")
        reason = "; ".join(str(error) for error in errors) if isinstance(errors, list) else ""
        return "Validation reject", reason or "The generated SQL did not pass validation."
    if not execution.get("success") or not isinstance(execution.get("rows"), list):
        return "Execution error", execution.get("error") or "Generated SQL could not be executed."
    if not correct:
        return "Wrong result", "Generated result rows did not match the gold result rows."
    return None, None


def _sample_schema(database_path: Path) -> str:
    uri = f"{Path(database_path).resolve().as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as connection:
        rows = connection.execute(
            "SELECT sql FROM sqlite_master "
            "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    return "\n".join(row[0] for row in rows)


def _evaluate_item(item: dict, base_url: str, database_path: Path, schema: str, timeout: float) -> dict:
    started = time.perf_counter()
    response = _request_generation(base_url, item["question"], schema, timeout)
    generation_latency = time.perf_counter() - started

    data = response.get("data")
    if not isinstance(data, dict):
        data = {}
    generated_execution = response.get("execution")
    if not isinstance(generated_execution, dict):
        generated_execution = {"success": False}
    validation = response.get("validation")
    if not isinstance(validation, dict):
        validation = {}
    gold_execution = execute_read_only(item["sql"], "sqlite", database_path)

    cache_latency = None
    cached_response = {}
    if response.get("success"):
        cache_started = time.perf_counter()
        cached_response = _request_generation(base_url, item["question"], schema, timeout)
        measured_cache_latency = time.perf_counter() - cache_started
        if cached_response.get("cached"):
            cache_latency = measured_cache_latency

    correct = bool(response.get("success")) and _same_result(generated_execution, gold_execution)
    failure_category, failure_reason = _failure_details(
        response, validation, generated_execution, correct
    )
    return {
        "id": item["id"],
        "difficulty": item["difficulty"],
        "question": item["question"],
        "gold_sql": item["sql"],
        "correct": correct,
        "validated": bool(response.get("success")) and bool(validation.get("valid")),
        "latency": generation_latency,
        "cache_latency": cache_latency if cached_response.get("cached") else None,
        "sql": data.get("sql", ""),
        "execution_error": generated_execution.get("error"),
        "api_error": response.get("error") or response.get("details"),
        "failure_category": failure_category,
        "failure_reason": failure_reason,
    }


def _rate(successes: int, total: int) -> str:
    return f"{successes}/{total} ({successes / total:.1%})" if total else "n/a"


def _format_latency(values: list) -> str:
    return f"{sum(values) / len(values):.3f}s" if values else "n/a"


def render_results(results: list, dataset_size: int) -> str:
    groups = [("Overall", results)]
    groups.extend(
        (difficulty.title(), [result for result in results if result["difficulty"] == difficulty])
        for difficulty in ("easy", "medium", "hard")
    )
    lines = [
        "# SQLGenAI Evaluation Results",
        "",
        f"Evaluated {len(results)} of {dataset_size} dataset questions.",
        "",
        "| Group | Execution accuracy | Validation pass rate | Average request latency | Cache-hit latency |",
        "|---|---:|---:|---:|---:|",
    ]
    for label, group in groups:
        latencies = [result["latency"] for result in group]
        cache_latencies = [result["cache_latency"] for result in group if result["cache_latency"] is not None]
        lines.append(
            f"| {label} | {_rate(sum(result['correct'] for result in group), len(group))} "
            f"| {_rate(sum(result['validated'] for result in group), len(group))} "
            f"| {_format_latency(latencies)} | {_format_latency(cache_latencies)} |"
        )
    lines.extend([
        "",
        "Execution accuracy compares result rows as a multiset; row order and column labels are ignored.",
        "Request latency includes HTTP generation and optional execution. Cache-hit latency is reported only when "
        "the repeated request is confirmed cached.",
        "",
        "## Failure analysis",
    ])
    categories = ("API error", "Validation reject", "Execution error", "Wrong result")
    failures = [result for result in results if not result["correct"]]
    for category in categories:
        category_failures = [result for result in failures if result["failure_category"] == category]
        lines.append(f"- **{category}:** {len(category_failures)}")

    if failures:
        lines.extend(["", "## Failed cases"])
        for category in categories:
            category_failures = [result for result in failures if result["failure_category"] == category]
            if not category_failures:
                continue
            lines.extend(["", f"### {category}"])
            for result in category_failures:
                lines.extend([
                    "",
                    f"#### {result['id']} ({result['difficulty']})",
                    f"- Question: {result['question']}",
                    f"- Reason: {result['failure_reason']}",
                    "- Generated SQL:",
                    *[f"    {line}" for line in (result["sql"] or "<empty>").splitlines()],
                    "- Gold SQL:",
                    *[f"    {line}" for line in result["gold_sql"].splitlines()],
                ])
    else:
        lines.extend(["", "No failed cases.", ""])
    return "\n".join(lines)


def run_evaluation(base_url: str, dataset_path: Path = DATASET_PATH,
                   database_path: Path = SAMPLE_DATABASE_PATH, timeout: float = 90.0) -> list:
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    initialize_sample_database(database_path)
    schema = _sample_schema(database_path)
    return [_evaluate_item(item, base_url, database_path, schema, timeout) for item in dataset]


def main():
    parser = argparse.ArgumentParser(description="Compare SQLGenAI results against the sample-database gold queries.")
    parser.add_argument("--url", default="http://127.0.0.1:5000", help="Base URL of the running SQLGenAI service")
    parser.add_argument("--timeout", type=float, default=90.0, help="HTTP timeout in seconds")
    args = parser.parse_args()

    results = run_evaluation(args.url, timeout=args.timeout)
    dataset_size = len(json.loads(DATASET_PATH.read_text(encoding="utf-8")))
    report = render_results(results, dataset_size)
    RESULTS_PATH.write_text(report, encoding="utf-8")
    print(report)
    print(f"\nSaved evaluation report to {RESULTS_PATH}")


if __name__ == "__main__":
    main()
