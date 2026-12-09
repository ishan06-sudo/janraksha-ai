import re

from .models import Category, Claim, ClaimKind, Extraction, Submission, WarningCategory
from .safety import ACCESS_CONDITION, REASSURANCE

# Capture only a short, explicitly written place name. Never infer a city from a landmark.
PLACE = re.compile(
    r"\b(?:near|in|at|outside)\s+([A-Z][\w'’-]*(?:\s+(?:of|the|[A-Z][\w'’-]*)){0,5}"
    r"(?:,\s*[A-Z][\w'’-]*(?:\s+(?:of|the|[A-Z][\w'’-]*)){0,3}){0,2})"
)
FLOOD = re.compile(r"\b(?:waterlogg(?:ing|ed)|flood(?:ed|ing|water)?|flash flood)\b", re.I)
TREND = re.compile(
    r"\b(?:rising water|water (?:level )?(?:\w+ ){0,3}(?:rising|increasing)|water (?:keeps|continues) rising)\b",
    re.I,
)
EXPOSURE = re.compile(r"\b(?:traffic|pedestrians?|cross(?:ing)?|two[- ]wheelers?|vehicles?|struggl\w*)\b", re.I)
UNKNOWN = re.compile(r"\b(?:don['’]t know|do not know|unknown|uncertain|not sure|unclear) (?:whether|if)\b", re.I)
WARNING = re.compile(r"\b(?:official|issued|active)\b.*\b(?:alert|warning)\b|\b(?:alert|warning)\b.*\bissued\b", re.I)
HAZARDS: tuple[tuple[Category, re.Pattern[str]], ...] = (
    ("flood", FLOOD),
    ("electrical", re.compile(r"\b(?:live wire|downed power line|sparking wire)\b", re.I)),
    ("fire", re.compile(r"\b(?:fire|smoke|flames)\b", re.I)),
    ("severe_weather", re.compile(r"\b(?:cyclone|thunderstorm|heavy rain|storm)\b", re.I)),
    ("road", re.compile(r"\b(?:blocked road|road blocked|fallen tree|road accident|collision)\b", re.I)),
    ("stranded", re.compile(r"\b(?:trapped|stranded|missing person)\b", re.I)),
    ("medical", re.compile(r"\b(?:injured|ambulance|medical help|unconscious)\b", re.I)),
)


def local_extract(report: Submission, forward: bool) -> Extraction | None:
    if not any(character.isalnum() for character in report.text):
        return None
    # Keep exact excerpts so they can pass the same provenance check as Gemini.
    sentences = re.split(r"(?<=[.!?।])\s+|\r?\n", report.text.strip())
    statements = [item for item in sentences if item.strip() and not UNKNOWN.search(item)]
    unknowns = [item.strip()[:180] for item in sentences if UNKNOWN.search(item)][:5]
    location = PLACE.search(report.text)
    match = next(
        ((category, pattern) for category, pattern in HAZARDS if any(pattern.search(item) for item in statements)),
        None,
    )
    category = match[0] if match else "unknown"
    lead = next((item for item in statements if match and match[1].search(item)), report.text)
    exposure = next((item for item in statements if item != lead and EXPOSURE.search(item)), "")
    summary = " ".join([lead, exposure]).strip()[:340]
    warning_categories: dict[Category, WarningCategory] = {
        "flood": "flood", "severe_weather": "severe_weather", "fire": "fire",
    }
    claims: list[Claim] = []
    for item in statements[:6]:
        original = item.strip()
        kind: ClaimKind = (
            "area_warning" if forward and WARNING.search(original) else "opinion" if REASSURANCE.search(original)
            else "resource" if ACCESS_CONDITION.search(original) else "observed_condition"
        )
        claims.append(Claim(
            kind=kind, statement=original[:180], excerpt=original[:360], source_id="report-text",
            warning_category=warning_categories.get(category) if kind == "area_warning" else None,
        ))
    questions = []
    if not forward and category == "flood":
        questions.append("Is anyone trapped, injured or unable to move away from the flooded area?")
    return Extraction(
        schema_version="1", incident_category=category, original_language=report.language,
        normalized_summary=summary, transcript=None, image_observations=[],
        reported_location=location[1] if location else None,
        location_precision="landmark" if location else "unknown", reported_event_time=None,
        reported_people_affected=None, reported_assistance_requirements=[], reported_danger_signals=[],
        extracted_claims=claims, conflicting_claims=[], missing_information=unknowns, clarification_questions=questions,
    )


def worsening_road_flood(text: str) -> bool:
    return bool(TREND.search(text) and EXPOSURE.search(text))
