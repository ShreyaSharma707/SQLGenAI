from flask import Flask
from unittest.mock import patch

from backend.middleware.auth import APIKeyAuth, auth, require_auth


def test_api_key_registry_verifies_configured_key():
    registry = APIKeyAuth()
    app = Flask(__name__)
    app.config["API_KEY"] = "secret"
    registry.init_app(app)

    assert registry.verify("secret") is True
    assert registry.verify("") is False
    assert registry.verify("unknown") is False


def test_api_key_verification_compares_every_candidate():
    registry = APIKeyAuth()
    registry.keys = {"first": {}, "second": {}}

    with patch("backend.middleware.auth.hmac.compare_digest", wraps=__import__("hmac").compare_digest) as compare:
        assert registry.verify("second") is True
        assert compare.call_count == 2


def test_require_auth_rejects_missing_and_invalid_keys(monkeypatch):
    app = Flask(__name__)
    app.config.update(REQUIRE_AUTH=True, API_KEY="valid")
    monkeypatch.setattr(auth, "keys", {"valid": {"name": "test", "rate_limit": 100}})

    @app.get("/protected")
    @require_auth
    def protected():
        return "ok"

    client = app.test_client()
    assert client.get("/protected").status_code == 401
    assert client.get("/protected", headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.get("/protected?api_key=valid").status_code == 401
    assert client.get("/protected", headers={"X-API-Key": "valid"}).data == b"ok"


def test_require_auth_can_be_disabled():
    app = Flask(__name__)
    app.config.update(REQUIRE_AUTH=False)

    @app.get("/protected")
    @require_auth
    def protected():
        return "ok"

    assert app.test_client().get("/protected").status_code == 200
