"""Join grounded evidence to hazard-specific protocols. Model text never becomes instructions."""

import re
from collections.abc import Iterable

from .models import Category, Evidence, Guidance, Hazard, Intent, Need, PriorityLevel
from .safety import ACCESS_CONDITION, CONTEXT, DENIED, ERS, NONLIVE, PRESENT, guidance_for, only_nonlive

ORDER: dict[PriorityLevel, int] = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, "UNKNOWN": 4}
CLAUSE = re.compile(r"(?<=[.!?।])\s+|[;\n]+|\s+(?:but|however)\s+", re.I)
EXPOSED = re.compile(r"\b(?:child(?:ren)?|elderly|older adult|pregnan\w*|wheelchair|disabled|people|family|passenger)\b", re.I)
VULNERABLE = re.compile(r"\b(?:child(?:ren)?|infants?|elderly|older adults?|pregnan\w*|wheelchairs?|disabled)\b", re.I)
OCCUPIED = re.compile(r"\b(?:inside|indoors|room|corridor|home|floor|stairwell|school|ward|basement)\b", re.I)
EXPOSURE = re.compile(r"\b(?:cross\w*|wading|traffic|pedestrians?|two[- ]wheelers?|vehicles?|occupied|inside|trapped|"
                      r"residents?|occupants?|children|elderly|wheelchairs?)\b", re.I)
HEARSAY = re.compile(r"\b(?:says?|said|claims?|claimed|heard|reportedly|according to|forwarded|rumou?rs?)\b"
                     r"|\b(?:locals?|residents?|neighbou?rs?|witness(?:es)?|posts?|messages?)\s+"
                     r"(?:have\s+)?(?:reported|told|allege\w*)\b", re.I)
UNCERTAIN = re.compile(r"\b(?:don['’]t know|do not know|not sure|unclear) (?:whether|if)\b"
                       r"|\b(?:unconfirmed|possibly|probably|might|may be|could be|allegedly)\b", re.I)
RELIEF = re.compile(r"\b(?:needs?|looking for|shortage of|lack of|ran out of|without|no)\s+"
                    r"(?:safe |drinking |clean |temporary )?(?:water|food|shelter|blankets)\b", re.I)
NEED_CUES: dict[Need, re.Pattern[str]] = {
    "medical": re.compile(r"\b(?:ambulance|medical (?:help|care|assistance)|first aid)\b", re.I),
    "rescue": re.compile(r"\b(?:rescue|evacuation)\s+(?:help|support|assistance|team)\b|\bneed(?:s)? (?:a )?rescue\b", re.I),
    "water": re.compile(r"\b(?:drinking|clean|safe|bottled) water\b|\b(?:needs?|without|no) water\b", re.I),
    "food": re.compile(r"\b(?:food|meals)\b", re.I),
    "shelter": re.compile(r"\b(?:shelter|blankets|accommodation)\b", re.I),
    "transport": re.compile(r"\b(?:transport|a ride)\b", re.I),
}
REQUEST_NEED = re.compile(r"\b(?:needs?|without|no|ran out|shortage|lack|looking for|request(?:s|ed)?|please send)\b", re.I)
NEGATED = re.compile(
    r"\b(?:no (?:one (?:is )?|signs of )?|not |without )"
    r"(?:trapped|stranded|breathing difficulty|difficulty breathing|shortness of breath|breathlessness|"
    r"unresponsive|unconscious|choking|seriously injured)\b", re.I,
)
MEDICAL_URGENT = re.compile(
    r"\b(?:cannot breathe|can't breathe|not breathing|difficulty breathing|breathing difficulty|shortness of breath|"
    r"struggl\w* to breathe|trouble breathing|breathlessness|unresponsive|unconscious|heavy bleeding|choking|gasping|"
    r"severe chest pain|won't wake up)\b"
    r"|सांस नहीं|साँस नहीं|saans nahi|ଶ୍ୱାସ ନେଇପାରୁ", re.I,
)
RISING = re.compile(r"\b(?:rising|increasing|sw[eé]pt|trapped|stranded|fast-moving)\b|पानी बढ़|paani badh", re.I)
WATER_TREND = re.compile(r"\b(?:rising water|water(?: level)? (?:has been |is |keeps )?(?:rising|increasing))\b"
                         r"|पानी बढ़|paani badh|ପାଣି ବଢ଼ୁଛି", re.I)
ASK = re.compile(r"\?|^\s*(?:should (?:i|we)|can (?:i|we)|what should|how (?:can|do)|is it safe|kya)\b", re.I)
REQUEST_START = re.compile(r"^\s*(?:what if|if there (?:is|were)|if someone|could there be|is there|"
                           r"(?:should|can|do) (?:i|we)|what should|how (?:can|do)|is it safe)\b", re.I)
BLOCKED_EXIT = re.compile(
    r"\b(?:exit|escape route|stairs?|stairwell)\b.{0,26}\b(?:blocked|flooded|filled with smoke|impassable)\b"
    r"|\b(?:blocked|flooded|impassable)\s+(?:exit|escape route|stairs?|stairwell)\b", re.I,
)
APPROX = re.compile(
    r"\b(?:around|about|approximately|roughly|nearly|at least|more than|up to|fewer than|"
    r"कम से कम|लगभग)\s+(?:\d{1,5}|[a-z]+)\s+(?:people|persons|occupants|residents|children|adults|passengers|लोग)\b"
    r"|\b\d{1,5}\s*(?:–|-|to)\s*\d{1,5}\s+(?:people|persons|occupants|residents|children|adults|passengers)\b",
    re.I,
)

PATTERNS: dict[Category, tuple[str, re.Pattern[str], re.Pattern[str], list[Need]]] = {
    category: (category.replace("_", " "), re.compile(hazard, re.I), re.compile(escalation, re.I), [])
    for category, hazard, escalation in CONTEXT
}
PATTERNS.update({
    "medical": ("Reported symptoms or injury", re.compile(
        r"\b(?:breath\w*|gasp\w*|bleed\w*|unconscious|unresponsive|injur\w*|chok\w*|seizure|"
        r"wheez\w*|chest pain|fainted|dizz\w*|won't wake up)\b|सांस नहीं|साँस नहीं|saans nahi|ଶ୍ୱାସ ନେଇପାରୁ",
        re.I,
    ), MEDICAL_URGENT, ["medical"]),
    "electrical": ("Possible energized equipment", re.compile(
        r"\b(?:live wires?|(?:downed|fallen|exposed) (?:power (?:lines?|cables?)|(?:electrical )?wires?)|"
        r"electrocut\w*|electrical shock|electric shock|(?:buzzing|arcing) (?:breaker|panel|meter)|"
        r"(?:power (?:lines?|cables?)|(?:electrical )?wires?)\s+(?:has |have )?(?:fell|fallen|down)|"
        r"spark\w* (?:from |at )?(?:power |electrical )?(?:wires?|outlets?|sockets?|cables?)|"
        r"(?:wires?|outlets?|sockets?|cables?|electrical panels?)\s+(?:are |is )?spark\w*)\b|बिजली का तार", re.I,
    ), re.compile(r"\b(?:shock\w*|electrocut\w*)\b", re.I), ["rescue"]),
    "flood": ("Reported floodwater", re.compile(r"\b(?:flood\w*|waterlogg\w*|water (?:is )?(?:pouring|flowing|coming) (?:into|in through))\b|" + WATER_TREND.pattern + r"|बाढ़|ବନ୍ୟା|বন্যা", re.I),
              re.compile(r"\b(?:drown\w*|trapped|swept away|can't get out|cannot get out)\b", re.I), ["rescue"]),
    "road": ("Reported collision or road obstruction", re.compile(
        r"\b(?:crash\w*|accident|collision|overturned|hit by|fallen (?:tree|branch)|road (?:is )?blocked)\b", re.I,
    ), re.compile(r"\b(?:trapped|unresponsive|seriously injured|heavy bleed\w*|on fire)\b", re.I), []),
    "severe_weather": ("Reported severe weather", re.compile(r"\b(?:cyclone|tornado|lightning|severe storm)\b|चक्रवात|ବାତ୍ୟା", re.I),
                       re.compile(r"\b(?:struck|trapped|roof ripped|cannot escape)\b", re.I), []),
    "stranded": ("Person stranded", re.compile(r"\b(?:trapped|stranded)\b|फंसे|phans gaye|ଆଟକି", re.I),
                 re.compile(r"\b(?:trapped|stranded)\b|फंसे|phans gaye|ଆଟକି", re.I), ["rescue"]),
    "relief": ("Reported shortage", RELIEF, re.compile(r"(?!)"), []),
    "infrastructure": ("Reported structural damage", re.compile(
        r"\b(?:roof|ceiling|wall|building|bridge|balcony|floor|beam|column)\b.{0,30}\b(?:collaps\w*|cav\w* in|"
        r"crumbl\w*|buckl\w*|crack\w*|sag\w*)\b|\b(?:collapsed|buckled|cracked|sagging)\s+"
        r"(?:roof|ceiling|wall|building|bridge|balcony|floor|beam|column)\b", re.I),
        re.compile(r"\b(?:trapped|occupied|people inside|debris falling|caving in|collapsing)\b", re.I), ["rescue"]),
})


def incident_clauses(text: str) -> list[str]:
    return [part.strip() for part in CLAUSE.split(text) if part.strip()]


def current_clauses(text: str) -> list[str]:
    return [part for part in incident_clauses(text) if not REQUEST_START.search(part) and not only_nonlive(part)]


def evidence_role(text: str) -> str:
    if HEARSAY.search(text):
        return "third_party"
    if UNCERTAIN.search(text):
        return "uncertain"
    if REQUEST_START.search(text):
        return "question"
    return "observation"

LOW_SUPPLY_PATTERNS: dict[Need, re.Pattern[str]] = {
    "water": re.compile(
        r"^\s*(?:(?:our|the|their)\s+)?"
        r"(?:drinking|clean|safe|bottled)\s+water"
        r"(?:\s+supplies)?\s+(?:is|are)\s+"
        r"(?:(?:almost|nearly)\s+)?"
        r"(?:finished|exhausted|depleted|running low|running out)\b"
        r"|^\s*we\s+are\s+running\s+low\s+on\s+"
        r"(?:drinking|clean|safe|bottled)\s+water\b",
        re.I,
    ),
    "food": re.compile(
        r"^\s*(?:(?:our|the|their)\s+)?"
        r"food(?:\s+supplies)?\s+(?:is|are)\s+"
        r"(?:(?:almost|nearly)\s+)?"
        r"(?:finished|exhausted|depleted|running low|running out)\b"
        r"|^\s*we\s+are\s+running\s+low\s+on\s+food\b",
        re.I,
    ),
}


def reported_shortages(text: str) -> list[Need]:
    if evidence_role(text) != "observation" or only_nonlive(text):
        return []

    return [
        need
        for need, pattern in LOW_SUPPLY_PATTERNS.items()
        if pattern.search(text)
    ]
def assistance(text: str) -> list[Need]:
    shortages = reported_shortages(text)

    if not REQUEST_NEED.search(text) or re.search(
        r"\b(?:no one needs|don't need|does not need|no need for)\b",
        text,
        re.I,
    ):
        return shortages

    return list(dict.fromkeys([
        *shortages,
        *(need for need, cue in NEED_CUES.items()
          if cue.search(text)),
    ]))


def matches_category(text: str, category: Category) -> bool:
    if category == "relief" and reported_shortages(text):
        return True
    return category in PATTERNS and bool(PATTERNS[category][1].search(NEGATED.sub(" ", DENIED.sub(" ", text))))


def support_excerpt(text: str) -> bool:
    return any(matches_category(text, category) for category in PATTERNS)


def detect(evidence: list[Evidence], primary: Category, active: bool) -> list[Hazard]:
    grounded = [item for item in evidence if item.state == "USER_REPORTED" and item.excerpt and item.evidence_id
                and item.kind not in ("opinion", "instruction", "area_warning") and evidence_role(item.excerpt) == "observation"]
    hazards = []
    for category, (subtype, _, escalation, requirements) in PATTERNS.items():
        hits = [item for item in grounded if any(
            matches_category(clause, category) for clause in (current_clauses(item.excerpt) if active else incident_clauses(item.excerpt))
        )]
        if not hits:
            continue
        combined = " ".join(NEGATED.sub(" ", DENIED.sub(" ", clause))
                            for item in hits for clause in current_clauses(item.excerpt))
        urgent = bool(escalation.search(combined))
        rationale = "The supporting report describes an immediate danger signal."
        if category == "electrical" and not urgent:
            wet_contact = re.search(
                r"\b(?:water|wet|flood\w*|spark\w*|arcing)\b.{0,60}\b(?:wire|socket|outlet|cable|panel|pedestrian)\w*\b"
                r"|\b(?:wire|socket|outlet|cable|panel)\w*\b.{0,60}\b(?:water|wet|flood\w*|spark\w*|arcing)\b",
                combined, re.I,
            )
            urgent = bool(wet_contact)
            rationale = "The report places electrical equipment near water or describes active arcing."
        exposure = combined
        if category == "flood" and not urgent:
            rising = bool(WATER_TREND.search(combined))
            exposed = [item for item in grounded if EXPOSURE.search(item.excerpt) and (
                item in hits or re.search(r"\b(?:water|flood\w*|road|stairwell)\b", item.excerpt, re.I)
            )]
            covered_exit = any(BLOCKED_EXIT.search(item.excerpt) for item in exposed)
            if rising and any(VULNERABLE.search(item.excerpt) for item in exposed) and covered_exit:
                hits.extend(item for item in exposed if item not in hits)
                urgent = True
                exposure += " " + " ".join(item.excerpt for item in exposed)
                rationale = "Rising water and an obstructed escape route are reported where vulnerable people are exposed."
            elif exposed and (rising or any(re.search(r"\b(?:struggl\w*|wading|cross\w*)\b", item.excerpt, re.I) for item in exposed)):
                hits.extend(item for item in exposed if item not in hits)
                combined += " rising"
                exposure += " " + " ".join(item.excerpt for item in exposed)
                rationale = "People or vehicles are reported in or beside floodwater."
            elif rising:
                combined += " rising"
                rationale = "Water is reported to be rising. Exposure and safe access are still unclear."
        if category == "fire" and not urgent and OCCUPIED.search(combined) and VULNERABLE.search(combined):
            urgent = True
            rationale = "Smoke or fire is reported in an enclosed area with vulnerable occupants."
        level: PriorityLevel = (
            "P3" if not active or category == "relief" else "P0" if urgent
            else "P1" if category in ("medical", "electrical", "gas", "fire", "chemical") or RISING.search(combined)
            else "P2"
        )
        needs = list(requirements) if level in ("P0", "P1") else []
        needs.extend(need for item in hits for need in assistance(item.excerpt))
        if category == "fire":
            hits.extend(item for item in grounded if item not in hits and item.kind == "resource"
                        and ACCESS_CONDITION.search(item.excerpt))
        hazards.append(Hazard(
            id=f"hazard-{category}", category=category, subtype=subtype, priority=level, status="inferred",
            evidence_ids=[item.evidence_id for item in hits if item.evidence_id],
            exposure=list(dict.fromkeys(match[0] for match in EXPOSED.finditer(exposure)))[:6],
            escalations=[rationale] if active and level in ("P0", "P1") else [],
            uncertainty="Independently unconfirmed. The assessment refers to the supplied evidence only.",
            needs=unique_needs(needs),
        ))
    return sorted(hazards, key=lambda item: (ORDER[item.priority], item.category != primary))


def detect_intent(text: str, proposed: Intent | None) -> Intent | None:
    ask = " ".join(part for part in incident_clauses(text) if ASK.search(part))
    if not ask:
        return None
    patterns: tuple[tuple[Intent, str], ...] = (
        ("electricity", r"\b(?:turn off|switch off|touch|unplug|breaker|shut off|cut the power)\b"),
        ("water_crossing", r"\b(?:cross|drive|walk)\b.*\b(?:water|flood\w*)\b|"
                           r"\b(?:water|flood\w*)\b.*\b(?:cross|drive|walk)\b"),
        ("escape", r"\b(?:leave|evacuate|escape|stay|lift|stairs|exit|get out|go outside)\b"),
        ("medical", r"\b(?:breathe|ambulance|symptom|bleeding|hospital|injury)\b"),
        ("resources", r"\b(?:shelter|supplies|food|drinking water)\b"),
    )
    for intent, pattern in patterns:
        if re.search(pattern, ask, re.I):
            return intent
    return proposed or "other"


def unique_needs(values: Iterable[Need]) -> list[Need]:
    return list(dict.fromkeys(values))


def plan(
    hazards: list[Hazard], primary: Category, severity: PriorityLevel, mode: str,
    intent: Intent | None, active: bool, obstructed: bool = False,
) -> tuple[list[Guidance], str | None]:
    base = guidance_for("unknown", severity, mode)
    if mode == "forward" or not active:
        return base, None
    ranked = [item for item in hazards if item.category != "relief"]
    ids = [item.id for item in ranked]
    evidence = list(dict.fromkeys(e for item in ranked for e in item.evidence_ids))
    actions = [base[0].model_copy(update={"action_id": "contact-112", "hazard_ids": ids, "evidence_ids": evidence})]
    categories = list(dict.fromkeys(item.category for item in ranked))
    if not categories and not hazards and severity == "P0" and primary != "unknown":
        categories.append(primary)
    # These are constraints, never claims that any route is actually safe.
    blocked_route = obstructed or bool({"electrical", "flood", "chemical", "earthquake", "infrastructure", "gas"} & set(categories))
    seen = {actions[0].text}
    for category in categories:
        related = next((item for item in ranked if item.category == category), None)
        for index, item in enumerate(guidance_for(category, severity, mode)[1:], start=1):
            text = item.text
            group = "avoid" if category in ("electrical", "flood", "chemical") else "when_safe"
            if category == "medical":
                group = "communicate"
            conditions = None
            if category == "road" and not any(need == "medical" for hazard in ranked for need in hazard.needs):
                text = "Keep clear of traffic and the obstruction. Describe the blocked area to responders from a safe place."
                group = "avoid"
                item = item.model_copy(update={"source": "Ministry of Home Affairs · ERSS", "url": ERS})
            if category == "fire" and blocked_route:
                # The ordinary stairway advice cannot determine whether a stairway
                # crosses a concurrently reported hazard, or whether to move at all.
                text = (
                    "Avoid the lift and keep away from the reported hazards. Tell the emergency call handler "
                    "which routes are affected and follow their instructions about moving or staying where you are."
                )
                group = "avoid"
                conditions = "Safe passage has not been established."
            if category == "gas" and blocked_route and len(ranked) > 1:
                text = "Avoid flames and electrical switches. Tell the emergency call handler about the gas and any hazards along the exit route."
                group = "avoid"
                conditions = "Safe passage has not been established."
            if category == "road" and {"electrical", "flood", "chemical"} & set(categories):
                text = "Keep clear of traffic and the reported hazards. Describe the obstruction or anyone who needs help from a safe place."
                group = "avoid"
                conditions = "Reaching the injured person may expose you to another hazard."
            if category == "earthquake" and {"fire", "gas", "chemical", "infrastructure"} & set(categories):
                text = "Tell the emergency call handler about the shaking and any smoke, fumes or structural damage. Follow their instructions about sheltering or leaving."
                group = "communicate"
                conditions = "Shelter and exit safety depend on the hazards at your location."
            if text in seen:
                continue
            seen.add(text)
            actions.append(item.model_copy(update={
                "text": text, "group": group, "action_id": f"{category}-{index}",
                **({"source": "Ministry of Home Affairs · ERSS", "url": ERS} if conditions else {}),
                "conditions": conditions, "hazard_ids": ids if conditions else [related.id] if related else [],
                "evidence_ids": evidence if conditions else related.evidence_ids if related else [],
            }))
        if category == "stranded" and related:
            actions.append(Guidance(
                text="Tell responders where the stranded person was last seen and which hazards prevent access.",
                source="Ministry of Home Affairs · ERSS", url=ERS, action_id="locate-stranded", group="communicate",
                hazard_ids=[related.id], evidence_ids=related.evidence_ids,
            ))
    for shortage in [item for item in hazards if item.category == "relief" and item.needs]:
        actions.append(Guidance(
            action_id="report-shortage", group="secondary", source="Ministry of Home Affairs · ERSS", url=ERS,
            text="After immediate threats are addressed, tell responders about the reported supply shortage.",
            hazard_ids=[shortage.id], evidence_ids=shortage.evidence_ids,
        ))
    answer = None
    if intent == "escape":
        answer = (
            "The report cannot establish a safe way out. Stay clear of the reported hazards and ask the emergency call handler whether to move or remain where you are."
            if blocked_route else "If smoke or fire is present, use stairs only if your escape route is clear. Avoid the lift. If you cannot leave safely, tell 112 exactly where you are."
            if "fire" in categories else "A safe way out has not been established. Ask the emergency call handler whether to move or remain where you are."
        )
    elif intent == "water_crossing":
        answer = "Avoid walking or driving through floodwater. Tell 112 if people are trapped or cut off."
    elif intent == "medical":
        answer = "Call 112 for serious symptoms or immediate danger. Pass on what you already know about the person's condition and follow the call handler's instructions."
    elif intent == "electricity":
        answer = "Keep clear of equipment or water that may be energized. Tell the emergency call handler about the electrical hazard."
    elif intent == "resources":
        answer = "Report the urgent danger and location first. Then tell responders which supplies or help are needed. Local availability is unverified."
    elif intent == "other":
        answer = actions[0].text if severity == "P0" else next((item.text for item in actions[1:] if item.group == "avoid"), None)
    return actions, answer


def reported_count(text: str, extracted: int | None) -> tuple[int | None, str | None]:
    if match := APPROX.search(text):
        return None, match[0]
    if extracted is not None:
        if anchored := re.search(rf"(?<!\d){extracted}\s+(?:people|persons|residents|occupants|children|adults|passengers)\b", text, re.I):
            return extracted, anchored[0]
    exact = list(re.finditer(r"\b(\d{1,5})\s+(?:people|persons|residents|occupants|children|adults|passengers)\b", text, re.I))
    if exact and len({match[1] for match in exact}) == 1:
        return int(exact[0][1]), exact[0][0]
    return None, None


def is_active(text: str, mode: str) -> bool:
    if mode != "incident":
        return mode == "simulation"
    if re.match(r"^\s*(?:fictional|hypothetical|training exercise|drill|roleplay)\b", text, re.I):
        return not only_nonlive(text)
    return not NONLIVE.search(text) or bool(PRESENT.search(text)) or any(
        support_excerpt(part) for part in current_clauses(text)
    )
