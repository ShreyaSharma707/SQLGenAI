from backend.services.cache import generate_cache_key


def test_cache_key_includes_question_schema_dialect_model_and_execution(monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "model-a")
    baseline = generate_cache_key("question", "users(id)", "sqlite")

    assert generate_cache_key("different question", "users(id)", "sqlite") != baseline
    assert generate_cache_key("question", "orders(id)", "sqlite") != baseline
    assert generate_cache_key("question", "users(id)", "postgresql") != baseline
    assert generate_cache_key("question", "users(id)", "sqlite", model="model-b") != baseline
    assert generate_cache_key("question", "users(id)", "sqlite", execute=True) != baseline


def test_cache_key_serialization_avoids_delimiter_collisions():
    first = generate_cache_key("q:a", "b", "sqlite")
    second = generate_cache_key("q", "a:b", "sqlite")
    assert first != second
