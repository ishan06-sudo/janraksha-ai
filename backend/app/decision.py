import collections
import re
from datetime import UTC, date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from .fallback import local_extract, worsening_road_flood
from .models import (
    ActionPacket,
    Answer,
    Category,
    Evidence,
    Extraction,
    Feed,
    FeedAlert,
    FollowUp,
    GeminiIssue,
    Result,
    Submission,
)
from .safety import ACCESS_CONDITION, REASSURANCE, assess_context, guidance_for, only_nonlive

ERS = "https://www.mha.gov.in/emergency-response-support-system-erss"
FLOODS = "https://dgfscdhg.gov.in/urban-floods"
NDMA = "https://sachet.ndma.gov.in/"
POLICY = "IN-2.0"
IST = ZoneInfo("Asia/Kolkata")
type Priority = Literal["P0", "P1", "P2", "P3", "UNKNOWN"]
type Mode = Literal["incident", "forward", "simulation"]
DANGER = re.compile(
    r"\b(trapped|stranded|drowning|cannot breathe|can't breathe|unconscious|seriously injured|"
    r"active fire|on fire|live wire|rising water|water (?:is )?rising|paani badh|phans gaye|fuse is sparking)\b"
    r"|फंसे हुए|पानी बढ़|ପାଣି ବଢ଼ୁଛି|আটকে পড়ে", re.I,
)
NEGATED_DANGER = re.compile(
    r"\b(?:(?:no one|nobody) (?:is |was )?|not )(?:trapped|stranded|drowning|unconscious|seriously injured)\b",
    re.I,
)
KNOWN_PERSON_DANGER = re.compile(r"\b(?:trapped|stranded|drowning|cannot breathe|can't breathe|unconscious|seriously injured)\b", re.I)
PRIVATE = re.compile(r"\b[^\s@]+@[^\s@]+\.[^\s@]+\b|(?<!\d)(?:\+?91[ .-]?)?[6-9]\d{4}[ .-]?\d{5}(?!\d)")
WARNING_TERMS = {
    "flood": re.compile(r"\bflood(?:ing)?\b|बाढ़|ବନ୍ୟା|বন্যা", re.I),
    "severe_weather": re.compile(r"\b(?:cyclone|cyclonic|thunderstorm|severe weather)\b|चक्रवात|ବାତ୍ୟା|ঘূর্ণিঝড়", re.I),
    "fire": re.compile(r"\b(?:wildfire|fire)\b|आग|ଅଗ୍ନିକାଣ୍ଡ|আগুন", re.I),
}
# The Khordha district administration records Patia and Bhubaneswar within Khordha.
# https://khordha.odisha.gov.in/en/basic-page/support-infrastructure
DISTRICT_ALIASES = {"bhubaneswar": ("Khordha", "Khordha, Odisha", "Khurda", "Khurda, Odisha")}


def clean(text: str) -> str:
    return PRIVATE.sub("[redacted]", text)


def fold(text: str) -> str:
    return " ".join(text.casefold().split())


def priority(report: Submission, extraction: Extraction | None, mode: Mode) -> tuple[Priority, str]:
    if mode == "forward":
        return "P3", "Forwarded information is reviewed as a claim. Immediate danger still warrants a call to 112."
    if mode != "simulation" and only_nonlive(report.text):
        return "P3", "The report is presented as historical or hypothetical. No active incident is established."
    transcript = extraction.transcript if extraction and report.audio else ""
    context = " ".join((report.text, transcript or ""))
    if DANGER.search(NEGATED_DANGER.sub(" ", context)) or (extraction and extraction.reported_danger_signals):
        return "P0", "The report may describe immediate danger. The signal is unverified and warrants prompt attention."
    assessed = assess_context(context)
    if assessed and assessed[1] == "P0":
        return assessed[1], assessed[2]
    if extraction and set(extraction.reported_assistance_requirements) & {"medical", "rescue", "shelter"}:
        return "P1", "The reporter may need time-sensitive assistance."
    if extraction and extraction.incident_category == "flood" and worsening_road_flood(report.text):
        return "P1", "The report describes rising water and people or traffic exposed to the flooded road."
    if assessed:
        return assessed[1], assessed[2]
    if extraction and extraction.incident_category != "unknown":
        return "P2", "A hazard or need was reported. Review the evidence and missing information."
    return "UNKNOWN", "There is insufficient information to assess urgency. If danger is immediate, call 112."


def next_question(
    category: Category, urgency: Priority, location: str | None, answers: list[Answer], danger_known: bool,
) -> FollowUp | None:
    addressed = {answer.question for answer in answers}
    if "danger" not in addressed and not danger_known and urgency in ("P0", "P1", "UNKNOWN"):
        prompt = (
            "Is anyone trapped, overcome by smoke or unable to get out safely?"
            if category == "fire" else "Is anyone trapped, seriously injured or in immediate danger?"
        )
        return FollowUp(id="danger", prompt=prompt, options=["Yes", "No", "Not sure"])
    if "location" not in addressed and not location and urgency != "P3":
        return FollowUp(id="location", prompt="What area or public landmark can you share from where you are?", options=["Not sure"])
    return None


def apply_answer(result: Result, answer: Answer) -> Result:
    answers = [*result.answers, answer]
    urgency = result.priority
    reason = result.priority_reason
    location = result.location
    added = []
    if answer.answer != "Not sure":
        if answer.question == "danger" and answer.answer == "Yes":
            urgency = "P0"
            reason = "The reporter said someone may be trapped, seriously injured or in immediate danger."
        if answer.question == "location":
            location = clean(answer.answer)
        added.append(Evidence(
            claim="Location clarification" if answer.question == "location" else "Immediate danger clarification",
            excerpt=clean(answer.answer), state="USER_REPORTED", source_type="Follow-up answer", source_id="follow-up",
            source_timestamp=None, verified_at=datetime.now(UTC), geography=location or "Area unspecified",
            explanation="The reporter supplied this answer. Existing danger signals and source limitations still apply.",
            evidence_id=f"answer-{answer.question}", kind="person" if answer.question == "danger" else "other",
        ))
    return result.model_copy(update={
        "version": result.version + 1, "priority": urgency, "priority_reason": reason, "location": location,
        "checklist": guidance_for(result.category, urgency, result.mode), "answers": answers,
        "evidence": [*result.evidence, *added],
        "next_question": next_question(result.category, urgency, location, answers, result.danger_known), "questions": [],
        "missing": [item for item in result.missing if item != "Area or nearby public landmark" or not location],
        "state": "REVIEW_REQUIRED" if urgency == "P0" and result.state != "NEEDS_RETRY" else result.state,
    })


def active_matches(
    feed: Feed, area: str, day: str, category: str | None, now: datetime,
) -> list[FeedAlert]:
    if not (feed.state in ("available", "partial") and feed.checked_at and area and day and category):
        return []
    if not 0 <= (now - feed.checked_at).total_seconds() <= 300:
        return []
    requested = date.fromisoformat(day)
    return [
        item for item in feed.alerts
        if fold(item.area) == fold(area) and category == item.category and item.effective <= now < item.expires
        and item.effective.astimezone(IST).date() <= requested <= min(item.expires, now).astimezone(IST).date()
    ][:3]


def analyze(
    identifier: str, version: int, created: datetime, mode: Mode, report: Submission,
    extraction: Extraction | None, provider: str | None, feed: Feed, gemini_issue: GeminiIssue | None = None,
) -> Result:
    now = datetime.now(UTC)
    used_fallback = False
    if extraction is None and mode != "simulation":
        extraction = local_extract(report, forward=mode == "forward")
        used_fallback = extraction is not None
    category = extraction.incident_category if extraction else "unknown"
    transcript = extraction.transcript if extraction and report.audio else ""
    assessed = assess_context(" ".join((report.text, transcript or "")))
    if assessed and (category == "unknown" or assessed[1] == "P0"):
        category = assessed[0]
    urgency, why = priority(report, extraction, mode)
    location = report.location or (extraction.reported_location if extraction else None)
    reported_time = extraction.reported_event_time if extraction else None
    danger_known = bool(
        KNOWN_PERSON_DANGER.search(NEGATED_DANGER.sub(" ", " ".join((report.text, transcript or ""))))
        or (extraction and set(extraction.reported_danger_signals) & {"trapped", "serious_injury"}),
    )
    observation = extraction.image_observations if extraction and report.image else []
    sources = {
        "report-text": report.text,
        "image-1": "\n".join(observation),
        "audio-1": extraction.transcript if extraction and report.audio else None,
    }
    checks: list[Evidence] = []
    warnings: dict[str, FeedAlert] = {}
    # Exact CAP area names can match a place explicitly present in the report.
    # A comma-delimited city is useful without guessing district or state membership.
    reported_area = report.location or (location if location and fold(location) in fold(report.text) else "")
    if mode == "incident" and reported_area:
        current_date = now.astimezone(IST).date().isoformat()
        parts = [part.strip() for part in reported_area.split(",")]
        district_areas = [alias for part in parts for alias in DISTRICT_ALIASES.get(fold(part), ())]
        for area in dict.fromkeys((reported_area, *parts[1:], *district_areas)):
            for item in active_matches(feed, area, current_date, category, now):
                warnings.setdefault(item.external_id, item)
    for claim in extraction.extracted_claims if extraction else []:
        source = sources[claim.source_id]
        supported = source and fold(claim.excerpt) in fold(source)
        source_type = {"report-text": "Text", "image-1": "Image observation", "audio-1": "Audio transcript"}
        evidence = Evidence(
            claim=clean(claim.excerpt[:180] if supported else claim.statement),
            excerpt=clean(claim.excerpt) if supported else "",
            evidence_id=f"evidence-{len(checks) + 1}", kind=claim.kind,
            state="USER_REPORTED" if supported else "UNVERIFIED",
            source_type=source_type[claim.source_id] if supported else "Model extraction",
            source_id=claim.source_id if supported else "unlinked",
            source_timestamp=reported_time if supported and claim.source_id != "image-1" else None,
            verified_at=now, geography=clean(location or "Area unspecified"),
            explanation="Attributed to the supplied report. Independent confirmation is pending."
            if supported else "The extracted claim could not be matched to a supplied source.",
        )
        if supported and (mode == "forward" or claim.kind == "area_warning"):
            evidence.state = (
                "STALE" if feed.state == "stale" else
                "SOURCE_UNAVAILABLE" if feed.state in ("unavailable", "disabled") else "UNVERIFIED"
            )
            evidence.explanation = (
                "The official feed is unavailable or stale. This claim remains unresolved."
                if feed.state in ("stale", "unavailable", "disabled") else
                "The sampled feed could not confirm this specific wording or event."
            )
        checks.append(evidence)
        warning_terms = WARNING_TERMS.get(claim.warning_category or "")
        if supported and claim.kind == "area_warning" and warning_terms and warning_terms.search(claim.excerpt):
            for item in active_matches(feed, report.warning_area, report.warning_date, claim.warning_category, now):
                warnings.setdefault(item.external_id, item)
    # Preserve contextual statements the model omitted without asserting their truth.
    if mode != "forward":
        for sentence in re.split(r"(?<=[.!?])\s+", report.text):
            excerpt = sentence.strip()[:360]
            if not excerpt or any(fold(excerpt) in fold(item.excerpt) for item in checks if item.excerpt):
                continue
            opinion = REASSURANCE.search(excerpt)
            resource = ACCESS_CONDITION.search(excerpt)
            if opinion or resource:
                checks.append(Evidence(
                    claim=clean(excerpt[:180]), excerpt=clean(excerpt), state="USER_REPORTED",
                    source_type="Text", source_id="report-text", source_timestamp=None, verified_at=now,
                    geography=clean(location or "Area unspecified"), evidence_id=f"evidence-{len(checks) + 1}",
                    kind="opinion" if opinion else "resource",
                    explanation="Reported reassurance does not lower risk." if opinion else
                    "A reported access condition does not establish a safe escape route.",
                ))
                if len(checks) >= 12:
                    break
    for warning in warnings.values():
        checks.append(Evidence(
            claim=f"An official {warning.category.replace('_', ' ') if warning.category else 'area'} warning covers {warning.area}.",
            excerpt=warning.headline, state="OFFICIALLY_CORROBORATED" if feed.state == "available" else "UNVERIFIED",
            source_type="NDMA SACHET CAP",
            evidence_id=f"warning-{warning.external_id}", kind="area_warning",
            source_id=warning.external_id, source_timestamp=warning.effective, verified_at=now,
            geography=warning.area, official_alert=warning,
            explanation=(
                "A current official warning matches the reported area and hazard. Its scope is the warning area."
                if feed.state == "available" else
                "An official document matched the area, but the feed was incomplete. Confirm the latest issuing status."
            ),
        ))
    # A model can suggest a conflict. Only display it if both sides exist in the provided input.
    conflicts: list[tuple[str, str]] = []
    originals = [fold(value) for value in sources.values() if value]
    if extraction:
        for left, right in extraction.conflicting_claims:
            if fold(left) != fold(right) and all(any(fold(side) in value for value in originals) for side in (left, right)):
                conflicts.append((clean(left), clean(right)))
    missing = [clean(item) for item in extraction.missing_information] if extraction else []
    if not location:
        missing.insert(0, "Area or nearby public landmark")
    if extraction and extraction.reported_people_affected is None and mode != "forward":
        missing.append("Number of people affected, if known")
    return Result(
        id=identifier, created_at=created, version=version, mode=mode,
        state=("NEEDS_RETRY" if not extraction or used_fallback else
               "REVIEW_REQUIRED" if conflicts or urgency in ("P0", "P1", "UNKNOWN") else "READY"),
        analysis_status=("synthetic" if mode == "simulation" else "local_fallback" if used_fallback
                         else "gemini" if extraction else "unavailable"),
        gemini_issue=gemini_issue,
        model=provider if extraction and not used_fallback else None,
        category=category,
        summary=clean(extraction.normalized_summary) if extraction else
        "AI analysis is unavailable. The report has no extracted facts yet.",
        language=clean(extraction.original_language) if extraction and extraction.original_language != "auto" else None,
        location=clean(location) if location else None,
        people_affected=extraction.reported_people_affected if extraction else None,
        needs=extraction.reported_assistance_requirements if extraction else [],
        priority=urgency, priority_reason=why, evidence=checks, conflicts=conflicts,
        missing=list(dict.fromkeys(missing)),
        questions=[],
        next_question=next_question(category, urgency, location, [], danger_known) if mode == "incident" else None,
        danger_known=danger_known,
        observations=[clean(item) for item in observation],
        policy_version=POLICY, checklist=guidance_for(category, urgency, mode),
        feed_state="synthetic" if mode == "simulation" else feed.state,
        feed_checked_at=feed.checked_at if mode != "simulation" else None, warnings=list(warnings.values()),
    )


def packet(result: Result) -> ActionPacket:
    return ActionPacket(
        label="Synthetic exercise" if result.mode == "simulation" else "Unmonitored prototype · Redacted action packet",
        incident_id=result.id, category=result.category, priority=result.priority, timestamp=result.created_at,
        evidence_counts=dict(collections.Counter(item.state for item in result.evidence)),
        risk_basis=result.priority_reason, missing_count=len(result.missing), verification=result.feed_state,
        guidance=[item.text for item in result.checklist],
        official_links=list(dict.fromkeys(
            [item.url for item in result.warnings] + [item.url for item in result.checklist]
        )),
        note="Report details and precise locations are excluded. Sharing only prepares the packet. "
             "Call 112 directly for immediate danger in India.",
    )
