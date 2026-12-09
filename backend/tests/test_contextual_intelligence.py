from datetime import UTC, datetime

import pytest

from backend.app.decision import analyze
from backend.app.hazards import detect_intent
from backend.app.models import Feed, Submission


@pytest.mark.parametrize("text", [
    "Water has entered the ground floor and is rising quickly.",
    "Water has entered our basement and is rising rapidly.",
    "Floodwater entered the building and is rising.",
])
def test_rising_indoor_flood(text):
    result = analyze(
        "flood-test",
        1,
        datetime.now(UTC),
        "incident",
        Submission(text=text, consent=True),
        None,
        None,
        Feed(
            state="not_applicable",
            checked_at=None,
            alerts=[],
        ),
    )

    hazards = {item.category: item for item in result.hazards}

    assert "flood" in hazards
    assert hazards["flood"].priority in ("P0", "P1")
    assert "rescue" in result.needs


@pytest.mark.parametrize("text", [
    "We are confused about whether to stay upstairs or go outside.",
    "We are unsure whether to evacuate.",
    "I am not sure whether to leave.",
    "Should we take the stairs?",
])
def test_escape_intent(text):
    assert detect_intent(text, None) == "escape"


def test_normal_statement_is_not_question():
    assert detect_intent("We are staying upstairs.", None) is None


def test_negated_flood_entry():
    result = analyze(
        "negative-test",
        1,
        datetime.now(UTC),
        "incident",
        Submission(
            text="Water has not entered our building.",
            consent=True,
        ),
        None,
        None,
        Feed(
            state="not_applicable",
            checked_at=None,
            alerts=[],
        ),
    )

    assert not any(
        item.category == "flood"
        for item in result.hazards
    )