from datetime import UTC, datetime

from backend.app.decision import next_question
from backend.app.models import Answer, Evidence, Hazard


def observation(text):
    return Evidence(
        claim=text,
        excerpt=text,
        state="USER_REPORTED",
        source_type="Text",
        source_id="report-text",
        source_timestamp=None,
        verified_at=datetime.now(UTC),
        geography="Test location",
        explanation="User-reported observation",
    )


def flood_hazard():
    return Hazard(
        id="hazard-flood",
        category="flood",
        subtype="Flooding",
        priority="P1",
        status="inferred",
        evidence_ids=[],
        exposure=[],
        escalations=[],
        uncertainty="Reported conditions",
        needs=["rescue"],
    )


def test_unrelated_evidence_does_not_suppress_question():
    question = next_question(
        "flood", "P1", "Test location", [], True,
        [flood_hazard()], "escape",
        [
            observation("The road is flooded."),
            observation("We are standing near the stairs."),
        ],
    )

    assert question is not None
    assert question.id == "escape_obstructed"


def test_known_blocked_route_is_not_asked_again():
    question = next_question(
        "flood", "P1", "Test location", [], True,
        [flood_hazard()], "escape",
        [observation("The escape route is blocked.")],
    )

    assert question is None


def test_skipped_question_is_not_repeated():
    question = next_question(
        "flood", "P1", "Test location",
        [Answer(question="escape_obstructed", answer="Skip")],
        True,
        [flood_hazard()], "escape", [],
    )

    assert question is None