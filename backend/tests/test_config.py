from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from backend.app.config import Settings
from backend.app.security import Sessions

from .conftest import extracted


def test_production_requires_firestore_and_independent_secret(monkeypatch):
    monkeypatch.setattr("backend.app.config.load_dotenv", lambda *_: None)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("STORE", "sqlite")
    with pytest.raises(ValueError, match="Production requires Firestore"):
        Settings.from_env()
    monkeypatch.setenv("STORE", "firestore")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "fictional-project")
    monkeypatch.setenv("SESSION_SECRET", "test-only-value" * 4)
    assert Settings.from_env().production


def test_local_persistent_session_key(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.config.load_dotenv", lambda *_: None)
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("STORE", "sqlite")
    monkeypatch.delenv("SESSION_SECRET", raising=False)
    monkeypatch.setenv("LOCAL_DB", str(tmp_path / "private.db"))
    first, second = Settings.from_env(), Settings.from_env()
    token = Sessions(first.session_secret).create()
    assert Sessions(second.session_secret).parse(token) is not None
    assert Sessions("other secret").parse(token) is None
    assert Sessions(first.session_secret).parse(token[:-1] + "ñ") is None


def test_extraction_rejects_future_or_timezone_naive_dates():
    future = datetime.now(UTC) + timedelta(days=1)
    for invalid in (future, datetime(2020, 1, 1)):
        raw = extracted("Synthetic report").model_dump()
        raw["reported_event_time"] = invalid
        with pytest.raises(ValidationError):
            type(extracted("Synthetic report")).model_validate(raw)
