from decimal import Decimal
import os
import logging
import json
from logging.handlers import RotatingFileHandler
from flask import Flask, render_template, jsonify
from flask_cors import CORS


def custom_json_provider(app):
    """Custom JSON provider for Flask 3.x+"""
    from flask.json.provider import DefaultJSONProvider
    
    class CustomJSONProvider(DefaultJSONProvider):
        def default(self, obj):
            if isinstance(obj, Decimal):
                return float(obj)
            return super().default(obj)
    
    return CustomJSONProvider


def create_app():
    app = Flask(__name__, template_folder="../templates")
    
    app.config["JSON_SORT_KEYS"] = False
    app.config["JSONIFY_PRETTYPRINT_REGULAR"] = True
    auth_setting = os.getenv("REQUIRE_AUTH", "false").strip().lower()
    if auth_setting not in {"true", "false"}:
        raise ValueError("REQUIRE_AUTH must be either true or false")
    app.config["REQUIRE_AUTH"] = auth_setting == "true"
    app.config["API_KEY"] = os.getenv("API_KEY", "")
    
    CORS(app, resources={r"/api/*": {"origins": "*"}})
    
    setup_logging(app)
    
    app.json = custom_json_provider(app)(app)
    
    from backend.middleware.rate_limit import init_limiter
    init_limiter(app)

    from backend.services.cache import init_cache
    init_cache(app)
    
    from backend.middleware.auth import auth
    auth.init_app(app)
    
    from backend.routes.generate import generate_bp
    app.register_blueprint(generate_bp, url_prefix="/api/v1")

    @app.route("/health")
    def health():
        return jsonify({
            "status": "healthy",
            "version": "1.0.0",
            "services": {
                "cache": "configured" if app.config.get("CACHE_TYPE") else "unavailable",
                "ai": "configured" if os.getenv("GROQ_API_KEY") else "unconfigured",
            }
        })

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"error": "Not found", "code": "NOT_FOUND"}), 404

    @app.errorhandler(500)
    def server_error(e):
        return jsonify({"error": "Internal server error", "code": "SERVER_ERROR"}), 500

    @app.errorhandler(429)
    def rate_limit_exceeded(e):
        return jsonify({"error": "Rate limit exceeded", "code": "RATE_LIMIT"}), 429

    return app


def setup_logging(app):
    os.makedirs("logs", exist_ok=True)
    
    log_level = logging.INFO
    
    class JsonFormatter(logging.Formatter):
        def format(self, record):
            return json.dumps({
                "time": self.formatTime(record),
                "level": record.levelname,
                "name": record.name,
                "message": record.getMessage()
            })
    
    formatter = JsonFormatter()
    
    file_handler = RotatingFileHandler(
        "logs/app.log",
        maxBytes=10485760,
        backupCount=5
    )
    file_handler.setFormatter(formatter)
    file_handler.setLevel(log_level)
    
    app.logger.addHandler(file_handler)
    app.logger.setLevel(log_level)