import os
import hashlib
import json
from typing import Optional
from flask_caching import Cache


cache = Cache()


def generate_cache_key(question: str, schema: str, dialect: str) -> str:
    data = f"{question}:{schema}:{dialect}"
    return hashlib.sha256(data.encode()).hexdigest()


def init_cache(app):
    redis_url = os.getenv("REDIS_URL", "simple://localhost")
    app.config["CACHE_TYPE"] = "RedisCache" if redis_url.startswith("redis") else "SimpleCache"
    app.config["CACHE_REDIS_URL"] = redis_url
    app.config["CACHE_DEFAULT_TIMEOUT"] = 3600
    cache.init_app(app)


def get_cached_result(key: str) -> Optional[str]:
    return cache.get(key)


def set_cached_result(key: str, value: str, timeout: int = 3600):
    cache.set(key, value, timeout=timeout)