import re

from .hazards import (
    MEDICAL_URGENT,
    assistance,
    evidence_role,
    incident_clauses,
    matches_category,
    support_excerpt,
    unique_needs,
)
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
HAZARDS: tuple[Category, ...] = (
    "flood", "electrical", "fire", "severe_weather", "road", "stranded", "medical",
    "infrastructure", "gas", "chemical", "earthquake", "relief",
)


def language_for(text: str, hint: str) -> str:
    if hint != "auto":
        return hint
    latin = bool(re.search(r"[a-z]", text, re.I))
    if re.search(r"[\u0900-\u0963\u0966-\u097f]", text):
        return "Hinglish" if len(re.findall(r"[a-z]{2,}", text, re.I)) >= 3 else "Hindi"
    if re.search(r"[\u0b00-\u0b7f]", text):
        return "Odia"
    if re.search(r"[\u0980-\u09ff]", text):
        return "Bengali"
    if len(re.findall(r"\b(?:paani|saans|ph[a-z]*ns[ei]|bijli|madad|dhua[nm]?|bachche|kya|raha|rahi|nahi)\b", text, re.I)) >= 2:
        return "Hinglish"
    english = re.search(r"\b(?:the|there|is|are|was|were|has|near|flood|water|smoke|fire|need|people|danger)\b", text, re.I)
    return "English" if latin and english else "auto"


def claim_kind(text: str, forward: bool = False) -> ClaimKind:
    if WARNING.search(text) and (forward or evidence_role(text) != "observation"):
        return "area_warning"
    if REASSURANCE.search(text):
        return "opinion"
    if matches_category(text, "medical"):
        return "symptom"
    if assistance(text) or (ACCESS_CONDITION.search(text) and not support_excerpt(text)):
        return "resource"
    if matches_category(text, "infrastructure"):
        return "infrastructure"
    if support_excerpt(text):
        return "hazard"
    if re.search(r"\b\d+\s+(?:people|children|adults|residents|occupants|passengers)\b", text, re.I):
        return "person"
    if re.search(r"\b(?:minutes?|hours?) ago|\bfor (?:the last )?\d+\s+(?:minutes?|hours?)\b", text, re.I):
        return "timeline"
    return "observed_condition"


def local_extract(report: Submission, forward: bool) -> Extraction | None:
    if not any(character.isalnum() for character in report.text):
        return None
    # Keep exact excerpts so they can pass the same provenance check as Gemini.
    statements = [item for item in incident_clauses(report.text) if evidence_role(item) != "question"]
    unknowns = [item[:180] for item in statements if UNKNOWN.search(item)][:5]
    direct = [item for item in statements if evidence_role(item) == "observation"]
    location = PLACE.search(" ".join(direct))
    category: Category = next((category for category in HAZARDS
                     if any(matches_category(item, category) for item in (statements if forward else direct))), "unknown")
    ranked = sorted(statements, key=lambda item: (
        evidence_role(item) != "observation", not bool(MEDICAL_URGENT.search(item)),
        not (support_excerpt(item) or EXPOSURE.search(item) or assistance(item)),
    ))
    selected: list[str] = []
    for item in ranked:
        if len(" ".join([*selected, item])) <= 360:
            selected.append(item)
    summary = " ".join(selected) or (ranked[0] if ranked else report.text)[:360]
    warning_categories: dict[Category, WarningCategory] = {
        "flood": "flood", "severe_weather": "severe_weather", "fire": "fire",
    }
    claims: list[Claim] = []
    picked = set(ranked[:8])
    for item in (item for item in statements if item in picked):
        if len(claims) >= 8:
            break
        original = item.strip()
        kind = claim_kind(original, forward)
        claims.append(Claim(
            kind=kind, statement=original[:180], excerpt=original[:360], source_id="report-text",
            warning_category=warning_categories.get(category) if kind == "area_warning" else None,
        ))
    questions = []
    if not forward and category == "flood":
        questions.append("Is anyone trapped, injured or unable to move away from the flooded area?")
    return Extraction(
        schema_version="1", incident_category=category, original_language=language_for(report.text, report.language),
        normalized_summary=summary, transcript=None, image_observations=[],
        reported_location=location[1] if location else None,
        location_precision="landmark" if location else "unknown", reported_event_time=None,
        reported_people_affected=None,
        reported_assistance_requirements=unique_needs(need for item in direct for need in assistance(item)),
        reported_danger_signals=[],
        extracted_claims=claims, conflicting_claims=[], missing_information=unknowns, clarification_questions=questions,
    )


def worsening_road_flood(text: str) -> bool:
    return bool(TREND.search(text) and EXPOSURE.search(text))
