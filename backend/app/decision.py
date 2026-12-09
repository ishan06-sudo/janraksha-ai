import collections
import re
from datetime import UTC, date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from .fallback import WARNING, claim_kind, language_for, local_extract, worsening_road_flood
from .hazards import (
    BLOCKED_EXIT,
    MEDICAL_URGENT,
    ORDER,
    WATER_TREND,
    assistance,
    current_clauses,
    detect,
    detect_intent,
    evidence_role,
    incident_clauses,
    is_active,
    plan,
    reported_count,
    support_excerpt,
    unique_needs,
)
from .models import (
    ActionPacket,
    Answer,
    Category,
    ClaimKind,
    Evidence,
    Extraction,
    Feed,
    FeedAlert,
    FollowUp,
    GeminiIssue,
    Guidance,
    Hazard,
    IncidentEvent,
    Intent,
    Result,
    Submission,
)
from .safety import REASSURANCE, assess_context

ERS = "https://www.mha.gov.in/emergency-response-support-system-erss"
FLOODS = "https://dgfscdhg.gov.in/urban-floods"
NDMA = "https://sachet.ndma.gov.in/"
POLICY = "IN-3.1"
IST = ZoneInfo("Asia/Kolkata")
type Priority = Literal["P0", "P1", "P2", "P3", "UNKNOWN"]
type Mode = Literal["incident", "forward", "simulation"]
DANGER = re.compile(
    r"\b(trapped|stranded|drowning|cannot breathe|can't breathe|unconscious|seriously injured|"
    r"active fire|on fire|phans gaye)\b"
    r"|फंसे हुए|আটকে পড়ে", re.I,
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
    if not is_active(report.text, mode):
        return "P3", "The report is presented as historical or hypothetical. No active incident is established."
    transcript = extraction.transcript if extraction and report.audio else ""
    context = "\n".join(part for part in current_clauses("\n".join((report.text, transcript or "")))
                        if evidence_role(part) == "observation" and not REASSURANCE.search(part))
    if DANGER.search(NEGATED_DANGER.sub(" ", context)):
        return "P0", "The report may describe immediate danger. The signal is unverified and warrants prompt attention."
    assessed = assess_context(context)
    if assessed and assessed[1] == "P0":
        return assessed[1], assessed[2]
    if extraction and extraction.incident_category == "flood" and worsening_road_flood(context):
        return "P1", "The report describes rising water and people or traffic exposed to the flooded road."
    if assessed:
        return assessed[1], assessed[2]
    if WATER_TREND.search(context):
        return "P1", "Water is reported to be rising. Exposure and safe access are still unclear."
    if context and extraction and extraction.incident_category != "unknown":
        return "P2", "A hazard or need was reported. Review the evidence and missing information."
    return "UNKNOWN", "There is insufficient information to assess urgency. If danger is immediate, call 112."


def next_question(
    category: Category, urgency: Priority, location: str | None, answers: list[Answer], danger_known: bool,
    hazards: list[Hazard] | None = None, intent: Intent | None = None, evidence: list[Evidence] | None = None,
) -> FollowUp | None:
    addressed = {answer.question for answer in answers}
    supported = "\n".join(
    clause
    for item in evidence or []
    if item.state == "USER_REPORTED"
    and item.kind not in ("opinion", "instruction", "area_warning")
    for clause in current_clauses(item.excerpt)
    if evidence_role(clause) == "observation"
    )
    options = ["Yes", "No", "Not sure", "Skip"]
    kinds = {item.category for item in hazards or []}
    if "breathing" not in addressed and "medical" in kinds and urgency in ("P0", "P1") and not re.search(
        r"\b(?:breathing normally|cannot breathe|can't breathe|not breathing|no breathing|gasping|"
        r"difficulty breathing|trouble breathing|struggling to breathe|shortness of breath)\b", supported, re.I,
    ):
        return FollowUp(id="breathing", prompt="Is the person breathing normally, if you already know?", options=options)
    if "electrical_contact" not in addressed and "electrical" in kinds and (
        intent == "electricity" or re.search(r"\b(?:shocked|shock|electrocut\w*|fell near)\b", supported, re.I)
    ) and not re.search(
        r"\b(?:still touching|in contact with|no one is touching|nobody is touching|no(?: one)? was shocked)\b", supported, re.I,
    ):
        return FollowUp(id="electrical_contact", prompt="From what you already know, is anyone still in contact with electricity?", options=options)
    if "escape_obstructed" not in addressed and intent == "escape" and kinds and not re.search(
        r"\b(?:blocked|clear|flooded|filled with smoke)\b.*\b(?:exits?|route|stairs?|stairwell)\b"
        r"|\b(?:exits?|route|stairs?|stairwell)\b.*\b(?:blocked|clear|flooded|filled with smoke)\b",
        supported, re.I,
    ):
        return FollowUp(id="escape_obstructed", prompt="From what you already know, is your escape route blocked? Do not investigate unsafe areas.", options=options)
    if not (addressed & {"danger", "breathing", "electrical_contact", "escape_obstructed"}) and not danger_known and urgency in ("P0", "P1", "UNKNOWN"):
        prompt = (
            "Is anyone trapped, overcome by smoke or unable to get out safely?"
            if category == "fire" else "Is anyone trapped, seriously injured or in immediate danger?"
        )
        return FollowUp(id="danger", prompt=prompt, options=options)
    if "location" not in addressed and not location and urgency != "P3":
        return FollowUp(id="location", prompt="What area or public landmark can you share from where you are?", options=["Not sure", "Skip"])
    return None


def add_event(result: Result, previous: Result | None, kind: Literal["Initial report", "Clarification", "Additional evidence", "Correction"]) -> Result:
    def event(value: Result, timestamp: datetime, label: Literal["Initial report", "Clarification", "Additional evidence", "Correction"]) -> IncidentEvent:
        return IncidentEvent(version=value.version, timestamp=timestamp, kind=label, priority=value.priority,
                             hazards=[item.category for item in value.hazards], verification=value.feed_state)
    old = (previous.timeline or [event(previous, previous.created_at, "Initial report")]) if previous else []
    return result.model_copy(update={"timeline": [*old, event(result, datetime.now(UTC), kind)][-20:]})


def reported_obstruction(checks: list[Evidence], answers: list[Answer]) -> bool:
    return any(answer.question == "escape_obstructed" and answer.answer == "Yes" for answer in answers) or any(
        item.state == "USER_REPORTED" and any(BLOCKED_EXIT.search(part) for part in current_clauses(item.excerpt))
        for item in checks
    )


def merge_update(previous: Result, update: Result) -> Result:
    # Appended observations do not revoke prior observations. Corrections use
    # the existing replacement endpoint when the reporter wants to supersede them.
    evidence_by_id = {item.evidence_id: f"v{update.version}-{item.evidence_id}" for item in update.evidence if item.evidence_id}
    fresh = [item.model_copy(update={"evidence_id": evidence_by_id.get(item.evidence_id or "")}) for item in update.evidence]
    checks = [*previous.evidence, *fresh][-48:]
    allowed = {item.evidence_id for item in checks}
    hazards = {item.category: item for item in previous.hazards}
    for item in update.hazards:
        prior = hazards.get(item.category)
        refs = list(dict.fromkeys([*(prior.evidence_ids if prior else []),
                                  *(evidence_by_id.get(key, key) for key in item.evidence_ids)]))
        priority_level = min(item.priority, prior.priority, key=ORDER.__getitem__) if prior else item.priority
        hazards[item.category] = item.model_copy(update={"priority": priority_level, "evidence_ids": refs})
    combined = [item.model_copy(update={"evidence_ids": [key for key in item.evidence_ids if key in allowed]})
                for item in sorted(hazards.values(), key=lambda item: ORDER[item.priority])]
    urgency = min(previous.priority, update.priority, key=ORDER.__getitem__)
    category = previous.category if previous.category != "unknown" else update.category
    intent = update.intent or previous.intent
    actions, answer_now = plan(combined, category, urgency, update.mode, intent, urgency != "P3" or bool(combined),
                               reported_obstruction(checks, previous.answers))
    location = update.location or previous.location
    danger_known = previous.danger_known or update.danger_known
    return update.model_copy(update={
        "category": category, "priority": urgency, "hazards": combined, "evidence": checks,
        "state": "REVIEW_REQUIRED" if update.state == "READY" and urgency in ("P0", "P1") else update.state,
        "priority_reason": previous.priority_reason if urgency == previous.priority else update.priority_reason,
        "checklist": actions, "answer_now": answer_now, "intent": intent, "danger_known": danger_known,
        "location": location, "answers": previous.answers, "needs": unique_needs([*previous.needs, *update.needs]),
        "missing": [item for item in update.missing if item != "Area or nearby public landmark" or not location],
        "people_count_basis": update.people_count_basis or previous.people_count_basis,
        "people_affected": update.people_affected if update.people_count_basis else previous.people_affected,
        "next_question": next_question(category, urgency, location, previous.answers, danger_known, combined, intent, checks),
    })


def apply_answer(result: Result, answer: Answer) -> Result:
    answers = [*result.answers, answer]
    urgency = result.priority
    reason = result.priority_reason
    location = result.location
    added = []
    confirmation = {
        ("danger", "Yes"): "Reporter confirms someone is in immediate danger.",
        ("breathing", "No"): "Reporter says the person is not breathing normally.",
        ("electrical_contact", "Yes"): "Reporter says someone remains in contact with electricity.",
        ("escape_obstructed", "Yes"): "Reporter says the escape route is blocked by a hazard.",
    }.get((answer.question, answer.answer))
    if answer.answer not in ("Not sure", "Skip"):
        if confirmation:
            urgency = "P0"
            reason = confirmation
        if answer.question == "location":
            location = clean(answer.answer)
        added.append(Evidence(
            claim=confirmation or ("Location clarification" if answer.question == "location" else "Safety clarification"),
            excerpt=clean(answer.answer), state="USER_REPORTED", source_type="Follow-up answer", source_id="follow-up",
            source_timestamp=None, verified_at=datetime.now(UTC), geography=location or "Area unspecified",
            explanation="The reporter supplied this answer. Existing danger signals and source limitations still apply.",
            evidence_id=f"answer-{answer.question}", kind="person" if answer.question == "danger" else "other",
        ))
    checks = [*result.evidence, *added]
    hazards = result.hazards
    confirmed_category = {"breathing": "medical", "electrical_contact": "electrical"}.get(answer.question)
    if confirmation and confirmed_category:
        hazards = [
            item.model_copy(update={"priority": "P0", "evidence_ids": [*item.evidence_ids, f"answer-{answer.question}"],
                                    "escalations": [*item.escalations, confirmation]})
            if item.category == confirmed_category else item for item in hazards
        ]
    actions, answer_now = plan(hazards, result.category, urgency, result.mode, result.intent, urgency != "P3" or bool(hazards),
                               reported_obstruction(checks, answers))
    if confirmation and confirmed_category:
        instruction = (
            "Tell the 112 call handler right away that the person is not breathing normally. Follow their first-aid instructions."
            if confirmed_category == "medical" else
            "Keep clear of the person and anything that may still be energized. Tell 112 that they are still in contact with electricity."
        )
        actions.insert(1, Guidance(
            text=instruction, source="Ministry of Home Affairs · ERSS", url=ERS,
            group="immediate", action_id=f"clarified-{confirmed_category}", hazard_ids=[f"hazard-{confirmed_category}"],
            evidence_ids=[f"answer-{answer.question}"],
        ))
        if result.intent in ("medical", "electricity"):
            answer_now = instruction
    revised = result.model_copy(update={
        "version": result.version + 1, "priority": urgency, "priority_reason": reason, "location": location,
        "checklist": actions, "answer_now": answer_now, "hazards": hazards, "answers": answers,
        "evidence": checks,
        "next_question": next_question(result.category, urgency, location, answers,
                                       result.danger_known, hazards, result.intent, checks), "questions": [],
        "missing": [item for item in result.missing if item != "Area or nearby public landmark" or not location],
        "state": "REVIEW_REQUIRED" if urgency == "P0" and result.state != "NEEDS_RETRY" else result.state,
    })
    return add_event(revised, result, "Clarification")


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
    context_text = "\n".join((report.text, transcript or "", *(
        extraction.image_observations if extraction and report.image else []
    )))
    direct = [part for part in current_clauses(context_text) if evidence_role(part) == "observation"]
    assessed = assess_context("\n".join(direct))
    if assessed and category == "unknown":
        category = assessed[0]
    urgency, why = priority(report, extraction, mode)
    location = report.location or (extraction.reported_location if extraction else None)
    reported_time = extraction.reported_event_time if extraction else None
    danger_known = bool(
        KNOWN_PERSON_DANGER.search(NEGATED_DANGER.sub(" ", " ".join(direct)))
        or any(MEDICAL_URGENT.search(part) for part in direct)
        or re.search(r"\b(?:no one|nobody) (?:is |was )?(?:trapped|injured|in danger)\b", " ".join(direct), re.I),
    )
    observation = extraction.image_observations if extraction and report.image else []
    sources = {
        "report-text": report.text,
        "image-1": "\n".join(observation),
        "audio-1": extraction.transcript if extraction and report.audio else None,
    }
    checks: list[Evidence] = []
    warnings: dict[str, FeedAlert] = {}
    source_types = {"report-text": "Text", "image-1": "Image observation", "audio-1": "Audio transcript"}

    def record_excerpt(excerpt: str, source_id: str, suggested: ClaimKind | None = None) -> Evidence:
        role = evidence_role(excerpt)
        kind = claim_kind(excerpt, mode == "forward")
        unverified = mode == "forward" or kind == "area_warning" or role in ("third_party", "uncertain", "question")
        explanation = (
            "Forwarded claim. Check the issuer and original notice independently." if mode == "forward" else
            "A third-party statement. Independent confirmation is pending." if role == "third_party" else
            "The reporter expressed uncertainty or asked a question." if role in ("uncertain", "question") else
            "Reported reassurance. This does not establish that conditions are safe." if kind == "opinion" else
            "Attributed to the supplied report. Independent confirmation is pending."
        )
        return Evidence(
            claim=clean(excerpt[:180]), excerpt=clean(excerpt), evidence_id=f"evidence-{len(checks) + 1}",
            kind=kind if kind != "observed_condition" or suggested is None else suggested,
            state="UNVERIFIED" if unverified else "USER_REPORTED",
            source_type=source_types[source_id], source_id=source_id,
            source_timestamp=reported_time if source_id != "image-1" else None,
            verified_at=now, geography=clean(location or "Area unspecified"), explanation=explanation,
        )
    # Exact CAP area names can match a place explicitly present in the report.
    # A comma-delimited city is useful without guessing district or state membership.
    reported_area = report.location or (location if location and fold(location) in fold(report.text) else "")
    if mode == "incident" and reported_area and is_active(report.text or transcript or "", mode):
        current_date = now.astimezone(IST).date().isoformat()
        parts = [part.strip() for part in reported_area.split(",")]
        district_areas = [alias for part in parts for alias in DISTRICT_ALIASES.get(fold(part), ())]
        for area in dict.fromkeys((reported_area, *parts[1:], *district_areas)):
            for warning_category in ("flood", "severe_weather"):
                if category == warning_category or any(
                    clause and support_excerpt(clause) and WARNING_TERMS[warning_category].search(clause)
                    for clause in direct
                ):
                    for item in active_matches(feed, area, current_date, warning_category, now):
                        warnings.setdefault(item.external_id, item)
    for claim in extraction.extracted_claims if extraction else []:
        source = sources[claim.source_id]
        supported = source and fold(claim.excerpt) in fold(source)
        excerpt = claim.excerpt
        if supported:
            excerpt = next((part for part in incident_clauses(source or "")
                            if fold(claim.excerpt) in fold(part)), claim.excerpt)[:360]
            if not any(item.source_id == claim.source_id and item.excerpt == clean(excerpt) for item in checks):
                checks.append(record_excerpt(excerpt, claim.source_id, claim.kind))
        else:
            checks.append(Evidence(
                claim=clean(claim.statement), excerpt="", evidence_id=f"evidence-{len(checks) + 1}", kind=claim.kind,
                state="UNVERIFIED", source_type="Model extraction", source_id="unlinked", source_timestamp=None,
                verified_at=now, geography=clean(location or "Area unspecified"),
                explanation="The extracted claim could not be matched to a supplied source.",
            ))
        warning_terms = WARNING_TERMS.get(claim.warning_category or "")
        if supported and claim.kind == "area_warning" and WARNING.search(excerpt) and warning_terms and warning_terms.search(excerpt):
            for item in active_matches(feed, report.warning_area, report.warning_date, claim.warning_category, now):
                warnings.setdefault(item.external_id, item)
    # Preserve contextual statements the model omitted without asserting their truth.
    if mode != "forward":
        for source_id, content in sources.items():
            for sentence in incident_clauses(content or ""):
                excerpt = sentence.strip()[:360]
                if len(checks) >= 18:
                    break
                if any(item.source_id == source_id and fold(excerpt) in fold(item.excerpt) for item in checks):
                    continue
                if evidence_role(excerpt) != "question" and (claim_kind(excerpt) != "observed_condition"
                        or evidence_role(excerpt) != "observation" or used_fallback):
                    checks.append(record_excerpt(excerpt, source_id))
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
    active = is_active(report.text or transcript or "", mode)
    hazards = detect(checks, category, active) if mode != "forward" else []
    if hazards and category not in {item.category for item in hazards}:
        category = hazards[0].category
    if mode == "incident" and not hazards and urgency in ("P2", "UNKNOWN"):
        category = "unknown"
        urgency = "UNKNOWN"
        why = "There is insufficient direct evidence to assess urgency. If danger is immediate, call 112."
    if active and hazards and ORDER[hazards[0].priority] < ORDER[urgency]:
        urgency = hazards[0].priority
        why = "The most urgent supporting evidence determines the overall severity."
    intent = detect_intent(" ".join((report.text, transcript or "")), extraction.user_intent if extraction else None)
    actions, answer_now = plan(hazards, category, urgency, mode, intent, active, reported_obstruction(checks, []))
    people, count_basis = reported_count(" ".join(direct), extraction.reported_people_affected if extraction else None)
    local_language = language_for(report.text, report.language)
    local_summary = local_extract(report, forward=mode == "forward") if extraction and not used_fallback and report.text and any(
        evidence_role(part) in ("third_party", "uncertain") for part in incident_clauses(report.text)
    ) else None
    missing = [clean(item) for item in extraction.missing_information] if extraction else []
    if not location:
        missing.insert(0, "Area or nearby public landmark")
    if extraction and not count_basis and mode != "forward":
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
        summary=clean((local_summary or extraction).normalized_summary) if extraction else
        "AI analysis is unavailable. The report has no extracted facts yet.",
        language=clean(extraction.original_language) if extraction and extraction.original_language != "auto"
        else (local_language if local_language != "auto" else None),
        location=clean(location) if location else None,
        people_affected=people, people_count_basis=clean(count_basis) if count_basis else None,
        needs=unique_needs([*(need for item in hazards for need in item.needs),
                            *(need for part in direct for need in assistance(part))]) if mode != "forward" else [],
        priority=urgency, priority_reason=why, evidence=checks, conflicts=conflicts,
        missing=list(dict.fromkeys(missing)),
        questions=[],
        next_question=next_question(category, urgency, location, [], danger_known, hazards, intent, checks)
        if mode == "incident" and active else None,
        hazards=hazards, intent=intent, answer_now=answer_now, feed_issue=feed.issue,
        danger_known=danger_known,
        observations=[clean(item) for item in observation],
        policy_version=POLICY, checklist=actions,
        feed_state="synthetic" if mode == "simulation" else feed.state,
        feed_checked_at=feed.checked_at if mode != "simulation" else None, warnings=list(warnings.values()),
    )


def packet(result: Result) -> ActionPacket:
    return ActionPacket(
        label="Synthetic exercise" if result.mode == "simulation" else "Unmonitored prototype · Redacted action packet",
        incident_id=result.id, category=result.category, priority=result.priority, timestamp=result.created_at,
        evidence_counts=dict(collections.Counter(item.state for item in result.evidence)),
        risk_basis=result.priority_reason, missing_count=len(result.missing), verification=result.feed_state,
        hazards=[item.category for item in result.hazards],
        guidance=[item.text for item in result.checklist],
        official_links=list(dict.fromkeys(
            [item.url for item in result.warnings] + [item.url for item in result.checklist]
        )),
        note="Report details and precise locations are excluded. Sharing only prepares the packet. "
             "Call 112 directly for immediate danger in India.",
    )
