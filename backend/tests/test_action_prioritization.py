from backend.app.hazards import plan
from backend.app.models import Hazard


def make_hazard(category, priority, needs=None):
    return Hazard(
        id=f"hazard-{category}",
        category=category,
        subtype=category,
        priority=priority,
        status="inferred",
        evidence_ids=[f"evidence-{category}"],
        exposure=[],
        escalations=[],
        uncertainty="User-reported evidence",
        needs=needs or [],
    )


def test_emergency_action_order():
    hazards = [
        make_hazard("relief", "P3", ["water"]),
        make_hazard("fire", "P1"),
        make_hazard("medical", "P0", ["medical"]),
    ]

    actions, _ = plan(
        hazards, "fire", "P0",
        "incident", None, True
    )

    order = {
        "immediate": 0,
        "avoid": 1,
        "communicate": 2,
        "when_safe": 3,
        "secondary": 4,
    }

    ranks = [order[item.group] for item in actions]

    assert ranks == sorted(ranks)
    assert actions[0].action_id == "contact-112"
    assert actions[-1].group == "secondary"


def test_order_independent_of_hazard_input():
    hazards = [
        make_hazard("flood", "P1"),
        make_hazard("electrical", "P0"),
        make_hazard("medical", "P0"),
    ]

    first, _ = plan(
        hazards, "flood", "P0",
        "incident", None, True
    )

    second, _ = plan(
        list(reversed(hazards)),
        "flood", "P0",
        "incident", None, True
    )

    assert [a.action_id for a in first] == [
        a.action_id for a in second
    ]


def test_conflicting_escape_guidance():
    hazards = [
        make_hazard("fire", "P0"),
        make_hazard("electrical", "P0"),
        make_hazard("flood", "P1"),
    ]

    actions, answer = plan(
        hazards, "fire", "P0",
        "incident", "escape", True
    )

    assert actions[0].action_id == "contact-112"
    assert all(
        "Use the stairs" not in item.text
        for item in actions
    )
    assert answer
    assert "cannot establish a safe way out" in answer