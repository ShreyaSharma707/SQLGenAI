from flask import request, jsonify
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address


limiter = Limiter(key_func=get_remote_address, default_limits=["100 per hour"])


def init_limiter(app):
    limiter.init_app(app)


def rate_limit(limit: str = "100 per hour"):
    def decorator(f):
        return limiter.limit(limit)(f)
    return decorator