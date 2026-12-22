import json

from flask import Blueprint, jsonify, request
from pydantic import ValidationError

from backend.middleware.auth import require_auth
from backend.middleware.rate_limit import rate_limit
from backend.models.schemas import GenerateRequest
from backend.services.ai_service import AIService, AIServiceError
from backend.services.cache import CacheUnavailable, generate_cache_key, get_cached_result, set_cached_result
from backend.services.execution import execute_read_only
from backend.services.prompts import build_prompt
from backend.services.sample_db import ensure_sample_database
from backend.services.sql_validator import validate_sql
from backend.utils.logger import logger

generate_bp = Blueprint("generate", __name__)


def _parse_ai_response(response):
    try:
        parsed = json.loads(response)
    except json.JSONDecodeError:
        start = response.find("{")
        end = response.rfind("}")
        if start >= 0 and end > start:
            try:
                parsed = json.loads(response[start:end + 1])
            except json.JSONDecodeError:
                parsed = {"sql": response.strip()}
        else:
            parsed = {"sql": response.strip()}

    if not isinstance(parsed, dict):
        return {"sql": ""}
    if "sql" not in parsed and "query" in parsed:
        parsed["sql"] = parsed["query"]
    parsed.setdefault("explanation", [])
    parsed.setdefault("tables_used", [])
    parsed.setdefault("complexity", "unknown")
    parsed.setdefault("warnings", [])
    if not isinstance(parsed.get("sql"), str):
        parsed["sql"] = ""
    return parsed


@generate_bp.route("/generate", methods=["POST"])
@rate_limit("30 per minute")
@require_auth
def generate():
    raw_data = request.get_json(silent=True)
    if not isinstance(raw_data, dict):
        return jsonify({"success": False, "error": "Invalid request", "details": "Expected a JSON object"}), 400

    question = raw_data.get("prompt") or raw_data.get("query") or raw_data.get("input") or raw_data.get("question")
    if question is None or question == "":
        return jsonify({
            "success": False,
            "error": "Invalid input",
            "details": "Expected a non-empty question string"
        }), 400
    schema = raw_data.get("schema", raw_data.get("table_schema", ""))
    if schema is None:
        schema = ""
    dialect = raw_data.get("dialect", "postgresql")
    execute = raw_data.get("execute", False)
    if not isinstance(execute, bool):
        return jsonify({"success": False, "error": "Invalid input", "details": "execute must be a boolean"}), 400
    try:
        request_data = GenerateRequest(question=question, table_schema=schema, dialect=dialect)
    except ValidationError as error:
        details = [
            {"field": ".".join(str(part) for part in item["loc"]), "message": item["msg"]}
            for item in error.errors()
        ]
        return jsonify({"success": False, "error": "Invalid input", "details": details}), 400
    question = request_data.question
    schema = request_data.table_schema or ""
    dialect = request_data.dialect

    try:
        cache_key = generate_cache_key(question, schema, dialect, execute=execute)
        try:
            cached = get_cached_result(cache_key)
        except CacheUnavailable as error:
            logger.warning("Cache unavailable; continuing without cache: %s", error)
            cached = None
        if cached:
            return jsonify({"success": True, **json.loads(cached), "cached": True})

        ai_service = AIService()
        feedback = None
        parsed_result = {}
        validation = {"valid": False, "errors": ["The model did not return SQL."]}
        execution_result = None

        for attempt in range(2):
            ai_response = ai_service.generate(build_prompt(question, schema, dialect, feedback))
            if not ai_response or not ai_response.strip():
                raise AIServiceError("Received an empty response from the AI service")

            parsed_result = _parse_ai_response(ai_response)
            sql = parsed_result["sql"]
            validation = validate_sql(sql, dialect)
            execution_result = None

            if not validation["valid"]:
                feedback = "SQL validation failed: " + "; ".join(validation["errors"])
            elif execute:
                try:
                    execution_result = execute_read_only(sql, dialect, ensure_sample_database())
                except (ValueError, RuntimeError) as error:
                    feedback = f"SQL execution failed: {error}"
                else:
                    break
            else:
                break

            if attempt == 1:
                break

        payload = {
            "data": parsed_result,
            "validation": validation,
        }
        if execute:
            payload["execution"] = execution_result or {
                "success": False,
                "error": feedback or "SQL could not be executed",
            }

        if validation["valid"] and (not execute or (execution_result and execution_result["success"])):
            try:
                set_cached_result(cache_key, json.dumps(payload))
            except CacheUnavailable as error:
                logger.warning("Cache unavailable; returning uncached response: %s", error)
        return jsonify({"success": True, **payload, "cached": False})

    except AIServiceError as error:
        logger.error("AI service error: %s", error)
        return jsonify({"success": False, "error": "AI service error", "details": str(error)}), 503
    except Exception:
        logger.exception("Unexpected SQL generation error")
        return jsonify({
            "success": False,
            "error": "Internal server error",
            "details": "Failed to generate SQL"
        }), 500
