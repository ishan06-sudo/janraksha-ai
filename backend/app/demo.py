from datetime import UTC, datetime

from fastapi import HTTPException

from .decision import analyze
from .models import Claim, Extraction, Feed, Result, Submission

DEMOS = {
    "flood": ("Water rising in Daya Nagar", "Paani badh raha hai. Two people are stranded near Daya Nagar bridge, Odisha. The access road is under water."),
    "photo": ("Water over a road", "The road near the market in Daya Nagar is covered in water. The attached illustration shows the view from the junction."),
    "forward": ("Unconfirmed dam collapse", "Forwarded message: Daya dam has collapsed. Everyone in Daya Nagar must evacuate now. Forward urgently."),
    "conflict": ("Conflicting person counts", "Two people stranded near Daya Nagar bridge. A later message says five people stranded near Daya Nagar bridge."),
    "relief": ("Shelter and water request", "Daya Nagar community hall needs shelter for six people and drinking water after the fictional storm."),
}


def demo_result(scenario: str, outage: bool) -> Result:
    if scenario not in DEMOS:
        raise HTTPException(404, "This scenario does not exist.")
    title, text = DEMOS[scenario]
    excerpts = {
        "flood": [("Two people are reportedly stranded.", "Two people are stranded near Daya Nagar bridge", "person"),
                  ("The access road is reportedly under water.", "The access road is under water", "observed_condition")],
        "photo": [("The illustration shows water over the road.", "Water covers a section of the roadway.", "observed_condition")],
        "forward": [("The forward claims a dam collapse.", "Daya dam has collapsed", "infrastructure"),
                    ("The forward instructs people to evacuate.", "Everyone in Daya Nagar must evacuate now", "instruction")],
        "conflict": [("One account reports two people.", "Two people stranded", "person"),
                     ("A second account reports five people.", "five people stranded", "person")],
        "relief": [("The hall reportedly needs shelter for six.", "shelter for six people", "person"),
                   ("Drinking water was requested.", "drinking water", "other")],
    }
    # Validate the fixtures through the same schema as Gemini output.
    claims = [
        Claim.model_validate({
            "kind": kind, "statement": statement, "source_id": "image-1" if scenario == "photo" else "report-text",
            "excerpt": excerpt, "warning_category": None,
        })
        for statement, excerpt, kind in excerpts[scenario]
    ]
    report = Submission(text=text, location="Daya Nagar, Odisha (fictional)", consent=True,
                        image="synthetic" if scenario == "photo" else None)
    extraction = Extraction.model_validate({
        "schema_version": "1", "incident_category": {
            "flood": "flood", "photo": "flood", "forward": "infrastructure", "conflict": "stranded", "relief": "relief",
        }[scenario],
        "original_language": "Hinglish" if scenario == "flood" else "English",
        "normalized_summary": {
            "flood": "A fictional report describes rising water and two people stranded near the Daya Nagar bridge.",
            "photo": "A fictional report describes a waterlogged road. The illustration alone cannot establish the location or time.",
            "forward": "A fictional forwarded message alleges a dam collapse and urges evacuation. Both claims need independent evidence.",
            "conflict": "Two fictional reports disagree on how many people are stranded near the same bridge.",
            "relief": "A fictional community hall requests drinking water and temporary shelter for six people.",
        }[scenario],
        "transcript": None, "image_observations": ["Water covers a section of the roadway."] if scenario == "photo" else [],
        "reported_location": None, "location_precision": "unknown", "reported_event_time": None,
        "reported_people_affected": {"flood": 2, "relief": 6}.get(scenario),
        "reported_assistance_requirements": ["rescue"] if scenario in ("flood", "conflict") else
        ["shelter", "water"] if scenario == "relief" else [],
        "reported_danger_signals": ["trapped"] if scenario in ("flood", "conflict") else [],
        "extracted_claims": claims,
        "conflicting_claims": [("Two people stranded", "five people stranded")] if scenario == "conflict" else [],
        "missing_information": ["Time of the observation"],
        "clarification_questions": [
            "Can the two reports be confirmed at the same landmark and time?"
            if scenario == "conflict" else "When was this first observed?"
        ],
    })
    now = datetime.now(UTC)
    result = analyze(
        f"demo-{scenario}", 1, now, "forward" if scenario == "forward" else "simulation",
        report, extraction, "Synthetic fixture", Feed(
            state="unavailable" if outage else "available", checked_at=now if not outage else None, alerts=[],
        ),
    )
    return result.model_copy(update={
        "mode": "simulation", "analysis_status": "synthetic", "feed_state": "unavailable" if outage else "synthetic",
        "summary": result.summary or title,
    })
