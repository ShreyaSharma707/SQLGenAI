import os
import hashlib
import json
from typing import Optional
from flask_caching import Cache
from redis.exceptions import RedisError


cache = Cache()


class CacheUnavailable(Exception):
    pass


def generate_cache_key(question: str, schema: str, dialect: str, model: Optional[str] = None,
                       execute: bool = False) -> str:
    if model is None:
        model = os.getenv("GROQ_MODEL") or "llama-3.1-8b-instant"
    data = json.dumps([question, schema, dialect, model, execute], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def init_cache(app):
    redis_url = os.getenv("REDIS_URL", "simple://localhost")
    app.config["CACHE_TYPE"] = "RedisCache" if redis_url.startswith("redis") else "SimpleCache"
    app.config["CACHE_REDIS_URL"] = redis_url
    app.config["CACHE_DEFAULT_TIMEOUT"] = 3600
    cache.init_app(app)


def get_cached_result(key: str) -> Optional[str]:
    try:
        return cache.get(key)
    except RedisError as error:
        raise CacheUnavailable("Redis cache read failed") from error


def set_cached_result(key: str, value: str, timeout: int = 3600):
    try:
        cache.set(key, value, timeout=timeout)
    except RedisError as error:
        raise CacheUnavailable("Redis cache write failed") from error