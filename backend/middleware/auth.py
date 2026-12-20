import os
import hmac
import time
from functools import wraps
from flask import request, jsonify, current_app


class APIKeyAuth:
    def __init__(self):
        self.keys = {}

    def add_key(self, key: str, name: str, rate_limit: int = 100):
        self.keys[key] = {"name": name, "rate_limit": rate_limit, "created_at": time.time()}

    def init_app(self, app):
        self.keys = {
            app.config.get("API_KEY", ""): {
                "name": "default",
                "rate_limit": app.config.get("DEFAULT_RATE_LIMIT", 100),
                "created_at": time.time()
            }
        }

    def verify(self, api_key: str) -> bool:
        if not api_key:
            return False
        return api_key in self.keys

    def get_rate_limit(self, api_key: str) -> int:
        return self.keys.get(api_key, {}).get("rate_limit", 100)


auth = APIKeyAuth()


def require_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        api_key = request.headers.get("X-API-Key") or request.args.get("api_key")
        
        if not api_key and current_app.config.get("REQUIRE_AUTH", True):
            return jsonify({"error": "API key required", "code": "AUTH_REQUIRED"}), 401
        
        if api_key and not auth.verify(api_key):
            return jsonify({"error": "Invalid API key", "code": "AUTH_INVALID"}), 401
        
        return f(*args, **kwargs)
    return decorated