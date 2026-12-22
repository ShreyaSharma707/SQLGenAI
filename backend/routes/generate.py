import html
import json
import logging
from flask import Blueprint, request, jsonify
from backend.services.ai_service import AIService, AIServiceError
from backend.services.cache import generate_cache_key, get_cached_result, set_cached_result
from backend.models.schemas import GenerateRequest
from backend.middleware.rate_limit import rate_limit
from backend.utils.logger import logger

generate_bp = Blueprint("generate", __name__)


@generate_bp.route("/generate", methods=["POST"])
@rate_limit("30 per minute")
def generate():
    raw_data = None
    prompt_input = None
    table_schema = ""
    dialect = "postgresql"

    try:
        raw_data = request.get_json(silent=True)
        
        if raw_data is None:
            raw_data = {}
            logger.warning("Empty or invalid JSON request")

        logger.info(f"Request data: {json.dumps(raw_data)[:200]}")

        prompt_input = (
            raw_data.get("prompt") or 
            raw_data.get("query") or 
            raw_data.get("input") or
            raw_data.get("question") or
            ""
        )

        if prompt_input is None or (isinstance(prompt_input, str) and not prompt_input.strip()):
            return jsonify({
                "success": False,
                "error": "Invalid input",
                "details": "Expected non-empty prompt string in 'prompt', 'query', or 'input' field"
            }), 400

        if not isinstance(prompt_input, str):
            return jsonify({
                "success": False,
                "error": "Invalid input type",
                "details": f"Expected string, got {type(prompt_input).__name__}"
            }), 400

        request_data = GenerateRequest.model_validate({
            "question": prompt_input,
            "schema": raw_data.get("schema", raw_data.get("table_schema", "")),
            "dialect": raw_data.get("dialect", "postgresql"),
        })
        prompt_input = request_data.question
        table_schema = request_data.table_schema or ""
        dialect = request_data.dialect

    except Exception as e:
        logger.error(f"Input parsing error: {e}")
        return jsonify({
            "success": False,
            "error": "Invalid request",
            "details": "Failed to parse request data"
        }), 400

    try:
        cache_key = generate_cache_key(prompt_input, table_schema or "", dialect)
        cached = get_cached_result(cache_key)
        
        if cached:
            logger.info(f"Cache hit: {cache_key[:16]}...")
            return jsonify({
                "success": True,
                "data": json.loads(cached),
                "result": cached,
                "cached": True
            })

        ai_prompt = f"""SQL ONLY. Keep it simple and correct.

For {dialect}, use ONLY this pattern for dates:
o.created_at >= NOW() - INTERVAL '6 months'  -- PostgreSQL
-- or: o.created_at >= DATE_SUB(CURDATE(), INTERVAL 6 MONTH)  -- MySQL

Output JSON only:
{{"sql": "SELECT c.name, SUM(oi.quantity * oi.price) AS total FROM customers c JOIN orders o ON c.id = o.customer_id JOIN order_items oi ON o.id = oi.order_id JOIN products p ON oi.product_id = p.id WHERE p.category = ? GROUP BY c.id, c.name, c.email ORDER BY total DESC LIMIT 10", "explanation": ["step"], "tables_used": ["customers", "orders", "order_items", "products"], "complexity": "simple", "warnings": []}}

Database: {dialect}
Schema: {table_schema or 'none'}
Question: {prompt_input}"""

        ai_service = AIService()
        result = ai_service.generate(ai_prompt)

        if not result or not result.strip():
            logger.error("Empty AI response")
            return jsonify({
                "success": False,
                "error": "AI service error",
                "details": "Received empty response from AI"
            }), 503

        try:
            parsed_result = json.loads(result)
        except json.JSONDecodeError:
            json_match = result.find("{")
            if json_match >= 0:
                try:
                    end = result.rfind("}") + 1
                    parsed_result = json.loads(result[json_match:end])
                except json.JSONDecodeError:
                    parsed_result = {"sql": result.strip(), "explanation": [], "tables_used": [], "complexity": "unknown", "warnings": ["Failed to parse AI response"]}
            else:
                parsed_result = {"sql": result.strip(), "explanation": [], "tables_used": [], "complexity": "unknown", "warnings": []}

        if "sql" not in parsed_result and "query" in parsed_result:
            parsed_result["sql"] = str(parsed_result.get("query", ""))

        sql_query = parsed_result.get("sql", "")
        
        if "order_items" in table_schema.lower() and "orders" in table_schema.lower():
            if "FROM order_items" in sql_query.upper() and "JOIN orders" not in sql_query.upper():
                if "customer_id" in sql_query.lower():
                    parsed_result["warnings"] = parsed_result.get("warnings", [])
                    parsed_result["warnings"].append("Warning: Using order_items without orders JOIN - may not include customer_id correctly")
        
        if "order_date" in sql_query.lower() and "created_at" not in sql_query.lower():
            parsed_result["warnings"] = parsed_result.get("warnings", [])
            parsed_result["warnings"].append("Note: Consider using 'created_at' instead of 'order_date'")

        set_cached_result(cache_key, json.dumps(parsed_result))
        logger.info(f"SQL generated and cached: {cache_key[:16]}...")

        return jsonify({
            "success": True,
            "data": parsed_result,
            "result": json.dumps(parsed_result),
            "cached": False
        })

    except AIServiceError as e:
        logger.error(f"AI service error: {e}")
        return jsonify({
            "success": False,
            "error": "AI service error",
            "details": str(e)
        }), 503

    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        return jsonify({
            "success": False,
            "error": "Internal server error",
            "details": "Failed to generate SQL"
        }), 500