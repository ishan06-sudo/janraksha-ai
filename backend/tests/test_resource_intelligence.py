import pytest

from backend.app.hazards import assistance, matches_category


@pytest.mark.parametrize(("text", "expected"), [
    ("Our drinking water is almost finished.", "water"),
    ("We are running low on bottled water.", "water"),
    ("Our food supplies are nearly exhausted.", "food"),
    ("Safe water is running out.", "water"),
    ("We are running low on food.", "food"),
])
def test_indirect_resource_shortage(text, expected):
    assert expected in assistance(text)
    assert matches_category(text, "relief")


@pytest.mark.parametrize("text", [
    "We have enough drinking water.",
    "Drinking water is not running low.",
    "Our food supplies are sufficient.",
    "Our food supplies are not exhausted.",
    "A neighbour says our drinking water is almost finished.",
])
def test_no_false_resource_shortage(text):
    assert assistance(text) == []
    assert not matches_category(text, "relief")


def test_existing_resource_requests():
    needs = assistance(
        "We need medical assistance, drinking water, food and shelter."
    )

    assert {"medical", "water", "food", "shelter"} <= set(needs)