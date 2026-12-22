import hashlib
import hmac
from functools import wraps
from flask import request, jsonify, current_app


class APIKeyAuth:
    def __init__(self):
        self.keys = {}

    def init_app(self, app):
        self.keys = {app.config.get("API_KEY", ""): {}}

    def verify(self, api_key: str) -> bool:
        if not api_key:
            return False
        candidate = hashlib.sha256(api_key.encode("utf-8")).digest()
        matched = False
        for configured_key in self.keys:
            configured = hashlib.sha256(configured_key.encode("utf-8")).digest()
            matched = hmac.compare_digest(candidate, configured) | matched
        return matched

auth = APIKeyAuth()


def require_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        api_key = request.headers.get("X-API-Key")
        
        if not api_key and current_app.config.get("REQUIRE_AUTH", True):
            return jsonify({"error": "API key required", "code": "AUTH_REQUIRED"}), 401
        
        if api_key and not auth.verify(api_key):
            return jsonify({"error": "Invalid API key", "code": "AUTH_INVALID"}), 401
        
        return f(*args, **kwargs)
    return decorated