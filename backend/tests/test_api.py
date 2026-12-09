import base64
import io
import uuid
import wave
from time import sleep

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.app.config import Settings
from backend.app.gemini import ExtractionUnavailable
from backend.app.main import MAX_BODY, create_app


def headers(client, key=None, version=None):
    csrf = client.get("/api/v1/session").json()["csrf"]
    values = {"X-CSRF-Token": csrf, "Idempotency-Key": key or str(uuid.uuid4())}
    if version is not None:
        values["If-Match"] = str(version)
    return values


def submit(client, text="Two people trapped near a flooded bridge.", **kwargs):
    return client.post(
        "/api/v1/incidents/analyze", headers=kwargs.pop("headers", None) or headers(client),
        json={"text": text, "consent": True, **kwargs},
    )


def test_private_intake_packet_correction_and_delete(client):
    first = submit(client, "Two people trapped. Call 9999999991 or ping name@example.org.", location="Private Test Location")
    assert first.status_code == 200, first.json()
    value = first.json()
    assert value["priority"] == "P0"
    assert value["priority_reason"]
    assert value["analysis_status"] == "gemini"
    assert value["evidence"][0]["state"] == "USER_REPORTED"
    assert "[redacted]" in value["evidence"][0]["excerpt"]
    assert value["people_affected"] is None
    address = "/api/v1/incidents/" + value["id"]
    found = client.get(address)
    assert found.status_code == 200
    assert found.headers["cache-control"] == "no-store"
    exported = client.get(address + "/action-packet")
    assert exported.status_code == 200
    for detail in ["Private Test Location", "name@example.org", "9999999991", "evidence excerpt"]:
        assert detail not in exported.text
    update = headers(client, version=1)
    body = {"text": "The bridge approach is flooded.", "consent": True}
    corrected = client.post(address + "/clarifications", json=body, headers=update)
    assert corrected.status_code == 200
    assert corrected.json()["version"] == 2
    assert client.post(address + "/clarifications", json=body, headers=update).json() == corrected.json()
    assert client.post(address + "/clarifications", json=body, headers=headers(client, version=1)).status_code == 409
    assert client.delete(address, headers=headers(client)).status_code == 204
    assert client.get(address).status_code == 404


def test_auth_csrf_and_demo_isolation(client):
    route = "/api/v1/incidents/analyze"
    body = {"text": "Fictional report", "consent": True}
    assert client.post(route, json=body, headers={"Idempotency-Key": str(uuid.uuid4())}).status_code == 401
    good = headers(client)
    assert client.post(route, json=body, headers={**good, "X-CSRF-Token": "invalid"}).status_code == 403
    assert client.post(route, json=body, headers={**good, "Sec-Fetch-Site": "cross-site"}).status_code == 403
    original_token = client.cookies.get("janraksha_session")
    assert original_token
    private = submit(client).json()
    client.cookies.clear()
    assert client.get("/api/v1/incidents/" + private["id"]).status_code == 401
    headers(client)
    assert client.get("/api/v1/incidents/" + private["id"]).status_code == 404
    assert client.delete("/api/v1/incidents/" + private["id"], headers=headers(client)).status_code == 404
    assert client.get("/api/v1/operator/incidents").status_code == 403
    assert client.post("/api/v1/operator/resource-assignments", json={"role": "administrator"}).status_code == 403
    result = client.get("/api/v1/demo/scenarios/flood").json()
    assert result["analysis_status"] == "synthetic"
    assert result["mode"] == "simulation"


@pytest.mark.parametrize("text", ["", "  ", "💧", "\u200b\u200c", "x" * 12001])
def test_empty_or_overlong_reports_are_rejected(client, text):
    assert submit(client, text=text).status_code == 422


def test_request_validation_bad_types_mime_and_limits(client):
    route = "/api/v1/incidents/analyze"
    assert client.post(route, headers=headers(client), json={"consent": False, "text": "Flood"}).status_code == 422
    assert client.post(route, headers=headers(client), json={"consent": 1, "text": "Flood"}).status_code == 422
    assert client.post(route, headers=headers(client), json={
        "consent": True, "text": "Report", "coordinates": {"latitude": 9999, "longitude": 9999},
    }).status_code == 422
    assert client.post(route, headers=headers(client), content="wrong type").status_code == 415
    bounded = {**headers(client), "Content-Type": "application/json", "Content-Length": str(MAX_BODY + 1)}
    assert client.post(route, headers=bounded, content="{}").status_code == 413
    assert submit(client, warning_date="2026-99-07").status_code == 422


def test_idempotency_is_per_private_session(client):
    key = str(uuid.uuid4())
    first = submit(client, headers=headers(client, key))
    assert first.status_code == 200
    assert submit(client, headers=headers(client, key)).json() == first.json()
    assert submit(client, text="Different content", headers=headers(client, key)).status_code == 409
    client.cookies.clear()
    second = submit(client, headers=headers(client, key))
    assert second.status_code == 200
    assert first.json()["id"] != second.json()["id"]


def test_restart_persistence_and_shared_quota(tmp_path):
    config = Settings(
        local_db=tmp_path / "persist.db", live_alerts=False, session_secret="fixed-for-this-test",
        daily_limit=1,
    )
    with TestClient(create_app(config)) as one:
        first = submit(one)
        assert first.status_code == 200
        cookie = one.cookies.get("janraksha_session")
        assert cookie
    with TestClient(create_app(config)) as two:
        two.cookies.set("janraksha_session", cookie)
        assert two.get("/api/v1/incidents/" + first.json()["id"]).json() == first.json()
        blocked = submit(two)
        assert blocked.status_code == 429
        assert blocked.headers["retry-after"]
        assert two.get("/health/ready").json() == {"status": "ready"}


def test_retry_after_provider_failure(tmp_path):
    class Unavailable:
        model = "unavailable-test-model"

        async def extract(self, *args):
            raise ExtractionUnavailable()

    settings = Settings(local_db=tmp_path / "retry.db", live_alerts=False)
    with TestClient(create_app(settings, provider=Unavailable())) as client:
        first = submit(client)
        assert first.json()["analysis_status"] == "local_fallback"
        assert first.json()["state"] == "NEEDS_RETRY"
        assert first.json()["priority"] == "P0"
        assert first.json()["evidence"][0]["state"] == "USER_REPORTED"
        assert first.json()["checklist"]
        retried = client.post(
            f'/api/v1/incidents/{first.json()["id"]}/retry',
            json={"text": "Two people trapped.", "consent": True}, headers=headers(client, version=1),
        )
        assert retried.status_code == 200
        assert retried.json()["version"] == 2


def test_flood_attribution_when_server_key_is_missing(tmp_path):
    report = (
        "Heavy rain caused severe waterlogging near Patia Square, Bhubaneswar. "
        "Water covers the road and several two-wheelers are struggling to pass. "
        "A shopkeeper said the water level has been increasing for the last 30 minutes. "
        "I noticed a fallen tree branch. I don't know whether drainage is blocked."
    )
    with TestClient(create_app(Settings(local_db=tmp_path / "fallback.db", live_alerts=False))) as client:
        value = submit(client, text=report).json()
        assert value["analysis_status"] == "local_fallback"
        assert value["gemini_issue"] == "missing_key"
        assert value["category"] == "flood"
        assert value["location"] == "Patia Square, Bhubaneswar"
        assert value["priority"] == "P1"
        assert value["model"] is None
        assert value["people_affected"] is None
        assert "Area or nearby public landmark" not in value["missing"]
        assert any(item["state"] == "UNVERIFIED" and "shopkeeper said" in item["excerpt"] for item in value["evidence"])
        assert any(item["state"] == "UNVERIFIED" and "whether drainage" in item["excerpt"] for item in value["evidence"])
        assert any(item["state"] == "USER_REPORTED" and "two-wheelers" in item["excerpt"] for item in value["evidence"])
        assert any("drainage" in item for item in value["missing"])
        assert any("Avoid walking or driving" in item["text"] for item in value["checklist"])


def test_feed_outage_misinformation_and_scenarios(client):
    value = client.post("/api/v1/misinformation/check", json={"text": "Dam collapsed", "consent": True},
                        headers=headers(client)).json()
    assert value["priority"] == "P3"
    assert value["evidence"][0]["state"] == "UNVERIFIED"
    assert value["feed_state"] == "disabled"
    assert client.get("/api/v1/official-alerts").json()["state"] == "disabled"
    assert len(client.get("/api/v1/demo/scenarios").json()) == 5
    demo = client.get("/api/v1/demo/scenarios/forward?outage=true").json()
    assert demo["feed_state"] == "unavailable"
    assert demo["analysis_status"] == "synthetic"
    assert {item["state"] for item in demo["evidence"]} == {"UNVERIFIED"}
    conflict = client.get("/api/v1/demo/scenarios/conflict").json()
    assert conflict["conflicts"] == [["Two people stranded", "five people stranded"]]


def b64(value: bytes) -> str:
    return base64.b64encode(value).decode()


def test_combined_media_and_invalid_media(client):
    png = io.BytesIO()
    Image.new("RGB", (20, 20), "navy").save(png, format="PNG")
    wav = io.BytesIO()
    with wave.open(wav, "wb") as handle:
        handle.setparams((1, 2, 16000, 2000, "NONE", "not compressed"))
        handle.writeframes(b"\0" * 4000)
    assert submit(client, image=b64(png.getvalue()), audio=b64(wav.getvalue())).status_code == 200
    assert submit(client, image=b64(b"file.svg"), text="Photo").status_code == 422
    assert submit(client, audio=b64(b"RIFF1234WAVEinvalid"), text="Audio").status_code == 422
    assert submit(client, image="invalid base64", text="Image").status_code == 422


def test_concurrent_replay_calls_provider_once(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    from .conftest import extracted

    class SlowProvider:
        model = "test-concurrent"
        calls = 0

        async def extract(self, report, *args):
            import asyncio

            self.calls += 1
            await asyncio.to_thread(sleep, .15)
            return extracted(report.text)

    provider = SlowProvider()
    settings = Settings(local_db=tmp_path / "race.db", live_alerts=False)
    with TestClient(create_app(settings, provider=provider)) as client, ThreadPoolExecutor(4) as pool:
        shared = headers(client)
        futures = [pool.submit(submit, client, headers=shared) for _ in range(4)]
        responses = [future.result() for future in futures]
        assert all(response.status_code in (200, 409) for response in responses)
        assert [response.status_code for response in responses].count(200) >= 1
        assert provider.calls == 1
        assert submit(client, headers=shared).status_code == 200
