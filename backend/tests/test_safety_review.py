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
    assert {item.state for item in result.evidence if item.kind == "opinion"} == {"UNVERIFIED"}
    assert all(item.state == "USER_REPORTED" for item in result.evidence if item.kind != "opinion")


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


def test_multi_hazard_plan_preserves_uncertainty_and_resolves_conflicting_routes():
    text = (
        "Water is rising through the flooded stairwell. Dense smoke is filling the corridor. "
        "An electrical outlet is sparking. A child has difficulty breathing. "
        "Around 12 people are here and we need drinking water. Should we take the stairs?"
    )
    result = analyze("mixed", 1, datetime.now(UTC), "incident", Submission(text=text, consent=True),
                     None, None, Feed(state="unavailable", issue="format", checked_at=None, alerts=[]))
    severities = {hazard.category: hazard.priority for hazard in result.hazards}
    assert severities == {"flood": "P1", "fire": "P0", "electrical": "P0", "medical": "P0", "relief": "P3"}
    assert result.priority == "P0"
    assert result.people_affected is None
    assert result.people_count_basis == "Around 12 people"
    assert result.answer_now and "cannot establish a safe way out" in result.answer_now
    assert result.next_question and result.next_question.id == "location"
    assert result.checklist[0].action_id == "contact-112"
    assert all("Use the stairs" not in item.text for item in result.checklist)
    assert {"immediate", "avoid", "communicate", "secondary"} <= {item.group for item in result.checklist}
    evidence_ids = {item.evidence_id for item in result.evidence}
    assert all(hazard.evidence_ids and set(hazard.evidence_ids) <= evidence_ids for hazard in result.hazards)
    assert all(set(item.evidence_ids) <= evidence_ids for item in result.checklist)


def test_historical_and_hypothetical_mentions_do_not_escalate_other_hazards():
    text = "Last year dense smoke filled the hall. There is waterlogging outside. What if someone is trapped?"
    result = analyze("context", 1, datetime.now(UTC), "incident", Submission(text=text, consent=True),
                     None, None, Feed(state="not_applicable", checked_at=None, alerts=[]))
    assert {item.category for item in result.hazards} == {"flood"}
    assert result.priority == "P2"


def test_append_update_joins_evidence_without_lowering_severity(client):
    initial = submit(client, "Dense smoke is filling the hall.", location="Training Block").json()
    route = f'/api/v1/incidents/{initial["id"]}'
    body = {"text": "Floodwater has covered the doorway. A neighbour needs drinking water.", "consent": True}
    auth = headers(client, version=1)
    response = client.post(route + "/updates", json=body, headers=auth)
    assert response.status_code == 200
    updated = response.json()
    assert updated["version"] == 2
    assert updated["location"] == "Training Block"
    assert updated["priority"] == "P0"
    assert {"fire", "flood", "relief"} <= {hazard["category"] for hazard in updated["hazards"]}
    assert len({item["evidence_id"] for item in updated["evidence"]}) == len(updated["evidence"])
    assert [item["kind"] for item in updated["timeline"]] == ["Initial report", "Additional evidence"]
    assert client.post(route + "/updates", json=body, headers=auth).json() == updated
    assert client.post(route + "/updates", json=body, headers=headers(client, version=1)).status_code == 409
    assert client.get(route).json() == updated


def test_obstructed_route_answer_changes_the_action_plan(client):
    value = submit(client, "Dense smoke is filling the hall. Should we leave?").json()
    assert value["next_question"]["id"] == "escape_obstructed"
    assert any("Use the stairs" in action["text"] for action in value["checklist"])
    response = client.post(
        f'/api/v1/incidents/{value["id"]}/answers', headers=headers(client, version=1),
        json={"question": "escape_obstructed", "answer": "Yes"},
    ).json()
    assert response["priority"] == "P0"
    assert "cannot establish a safe way out" in response["answer_now"]
    assert all("Use the stairs" not in action["text"] for action in response["checklist"])
    assert response["timeline"][-1]["kind"] == "Clarification"


def test_breathing_answer_escalates_medical_hazard_and_links_immediate_action(client):
    value = submit(client, "A visitor is wheezing. Do we need an ambulance?", location="Test Hall").json()
    assert value["priority"] == "P1"
    assert value["next_question"]["id"] == "breathing"
    response = client.post(
        f'/api/v1/incidents/{value["id"]}/answers', headers=headers(client, version=1),
        json={"question": "breathing", "answer": "No"},
    ).json()
    assert response["priority"] == "P0"
    assert response["hazards"][0]["priority"] == "P0"
    assert response["next_question"] is None
    assert "not breathing normally" in response["answer_now"]
    assert any(action["group"] == "immediate" and "answer-breathing" in action["evidence_ids"]
               for action in response["checklist"])


def test_electrical_and_occupant_exposure_use_separate_evidence():
    report = Submission(text=(
        "Water is rising inside the flooded stairwell. Children are inside and the stairwell is blocked. "
        "A power cable fell into the water. An older adult is wheezing. "
        "We need an ambulance, temporary shelter, food, drinking water and transport. "
        "A neighbour says the whole building collapsed. Should we switch off the breaker?"
    ), location="Test Lane", consent=True)
    result = analyze("local", 1, datetime.now(UTC), "incident", report, None, None,
                     Feed(state="unavailable", checked_at=None, alerts=[]))
    hazards = {item.category: item for item in result.hazards}
    assert hazards["electrical"].priority == "P0"
    assert hazards["flood"].priority == "P0"
    assert hazards["medical"].priority == "P1"
    assert "infrastructure" not in hazards
    assert {"rescue", "medical", "water", "food", "shelter", "transport"} <= set(result.needs)
    assert result.answer_now and "energized" in result.answer_now
    assert result.language == "English"
    assert any(entry.state == "UNVERIFIED" and "neighbour says" in entry.excerpt for entry in result.evidence)


def test_gemini_substring_cannot_drop_attribution_or_negation():
    from backend.app.models import Claim

    from .conftest import extracted

    text = "A colleague heard there is a live wire in the lobby. No one is trapped. The street is blocked."
    extraction = extracted(text, incident_category="electrical", extracted_claims=[
        Claim(kind="hazard", statement="There is a live wire", excerpt="a live wire in the lobby",
              source_id="report-text", warning_category=None),
        Claim(kind="person", statement="Trapped", excerpt="trapped", source_id="report-text", warning_category=None),
    ])
    report = Submission(text=text, consent=True)
    result = analyze("provider", 1, datetime.now(UTC), "incident", report, extraction, "mock",
                     Feed(state="not_applicable", checked_at=None, alerts=[]))
    assert result.priority != "P0"
    assert not {"electrical", "stranded"} & {item.category for item in result.hazards}
    assert result.evidence[0].state == "UNVERIFIED"
    assert result.evidence[0].excerpt.startswith("A colleague heard")


@pytest.mark.parametrize(("text", "language"), [
    ("पानी बढ़ रहा है। लोग फंसे हुए हैं।", "Hindi"),
    ("ବନ୍ୟା ହୋଇଛି।", "Odia"),
    ("বন্যা হয়েছে।", "Bengali"),
    ("Paani badh raha hai, madad chahiye.", "Hinglish"),
])
def test_fallback_recognizes_input_language(text, language):
    result = analyze("language", 1, datetime.now(UTC), "incident", Submission(text=text, consent=True), None, None,
                     Feed(state="not_applicable", checked_at=None, alerts=[]))
    assert result.language == language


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
@pytest.mark.parametrize("text", [
    "Electrical sockets are almost underwater.",
    "Several power outlets are submerged.",
    "Our electrical panel is partially submerged.",
    "Electricity is still on, and some electrical sockets are almost underwater.",
])
def test_submerged_electrical_hazards(text):
    result = analyze(
        "electrical-test",
        1,
        datetime.now(UTC),
        "incident",
        Submission(text=text, consent=True),
        None,
        None,
        Feed(
            state="not_applicable",
            checked_at=None,
            alerts=[]
        ),
    )

    hazards = {item.category: item for item in result.hazards}

    assert "electrical" in hazards
    assert hazards["electrical"].priority == "P0"
    assert result.priority == "P0"
    assert hazards["electrical"].evidence_ids


@pytest.mark.parametrize("text", [
    "Electrical sockets are not underwater.",
    "No electrical sockets are submerged.",
    "A neighbour says electrical sockets are underwater.",
])
def test_unconfirmed_electrical_hazards(text):
    result = analyze(
        "electrical-negative-test",
        1,
        datetime.now(UTC),
        "incident",
        Submission(text=text, consent=True),
        None,
        None,
        Feed(
            state="not_applicable",
            checked_at=None,
            alerts=[]
        ),
    )

    assert not any(
        item.category == "electrical"
        for item in result.hazards
    )