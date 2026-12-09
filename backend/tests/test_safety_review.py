import base64
import io
import wave
from datetime import UTC, datetime

import pytest
from PIL import Image

from backend.app.decision import analyze, priority
from backend.app.models import Feed, Submission

from .test_api import headers, submit


@pytest.mark.parametrize(("text", "expected"), [
    ("Heavy black smoke is filling the stairwell of our apartment.", "P0"),
    ("A neighbour says there is nothing serious, but the hall is filling with dense smoke.", "P0"),
    ("No fire or smoke in the lobby. We are testing the alarm.", "UNKNOWN"),
    ("Last year dense smoke filled the lobby.", "P3"),
    ("Fictional drill: thick smoke is spreading across the landing.", "P3"),
    ("Last month the alarm failed, but thick smoke is filling our corridor right now.", "P0"),
    ("A strong smell of gas in the kitchen and a hissing sound.", "P0"),
    ("There is a car accident and one passenger is unresponsive.", "P0"),
    ("A chemical spill left people choking indoors.", "P0"),
    ("Ground is shaking and debris is falling from the ceiling.", "P0"),
    ("The library roof collapsed with several people inside.", "P0"),
    ("Unknown sound and nobody has reported an injury.", "UNKNOWN"),
])
def test_contextual_safety_triage(text, expected):
    assert priority(Submission(text=text, consent=True), None, "incident")[0] == expected


def test_smoke_evidence_and_safe_escape_survive_degraded_providers():
    text = (
        "Dense smoke is spreading into the corridor from the cooker. "
        "My flatmate says it is nothing serious. The lift is working on our fourth floor."
    )
    result = analyze("smoke", 1, datetime.now(UTC), "incident", Submission(text=text, consent=True),
                     None, None, Feed(state="not_applicable", checked_at=None, alerts=[]))
    assert (result.category, result.priority, result.feed_state) == ("fire", "P0", "not_applicable")
    assert any("stairs" in item.text and "Avoid the lift" in item.text for item in result.checklist)
    assert any("floor and room" in item.text for item in result.checklist)
    assert any("nothing serious" in item.excerpt for item in result.evidence)
    assert any("lift is working" in item.excerpt for item in result.evidence)
    assert all(item.state == "USER_REPORTED" for item in result.evidence)


def test_clarifications_are_versioned_idempotent_and_do_not_erase_danger(client):
    first = submit(client, "Thick smoke is filling the apartment hallway.").json()
    url = f'/api/v1/incidents/{first["id"]}/answers'
    answer = {"question": "danger", "answer": "No"}
    sent = client.post(url, json=answer, headers=headers(client, version=1))
    assert sent.status_code == 200
    payload = sent.json()
    assert payload["priority"] == "P0"
    assert payload["version"] == 2
    assert payload["next_question"]["id"] == "location"
    assert client.post(url, json=answer, headers=headers(client, version=1)).json() == payload
    assert client.post(url, json=answer, headers=headers(client, version=2)).status_code == 422
    response = client.post(url, json={"question": "location", "answer": "Not sure"}, headers=headers(client, version=2))
    assert response.status_code == 200
    assert response.json()["next_question"] is None
    assert len(response.json()["answers"]) == 2


def test_first_question_skips_an_already_reported_trapped_person(client):
    first = submit(client, "Someone is trapped in a smoke-filled stairwell.").json()
    assert first["priority"] == "P0"
    assert first["next_question"]["id"] == "location"


@pytest.mark.parametrize("kind", ["image", "audio"])
def test_supported_attachment_can_submit_without_text(client, kind):
    data = io.BytesIO()
    if kind == "image":
        Image.new("RGB", (16, 16), (50, 100, 120)).save(data, format="PNG")
    else:
        with wave.open(data, "wb") as wav:
            wav.setparams((1, 2, 16000, 100, "NONE", "Uncompressed"))
            wav.writeframes(b"\x00\x00" * 100)
    response = submit(client, "", **{kind: base64.b64encode(data.getvalue()).decode()})
    assert response.status_code == 200
