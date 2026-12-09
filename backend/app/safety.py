"""Deterministic, attributed emergency policy. Never use model-written instructions."""

import re
from typing import Literal

from .models import Category, Guidance

PolicyPriority = Literal["P0", "P1", "P2", "P3", "UNKNOWN"]
ERS = "https://www.mha.gov.in/emergency-response-support-system-erss"
NDMA = "https://sachet.ndma.gov.in/"
FIRE = "https://www.london-fire.gov.uk/safety/the-home/escape-plan/escape-plan-blocks-of-flats"
FIRST_AID = "https://111.wales.nhs.uk/encyclopaedia/f/article/firstaid/"
FLOODS = "https://dgfscdhg.gov.in/urban-floods"
NONLIVE = re.compile(
    r"\b(?:fiction(?:al)?|hypothetical|training exercise|drill|roleplay|last (?:year|month)|"
    r"(?:years?|months?) ago|fire (?:is|was) extinguished|floodwater has receded)\b", re.I,
)
PRESENT = re.compile(r"\b(?:right now|currently|still (?:trapped|spreading|burning)|started again|happening now)\b", re.I)
REASSURANCE = re.compile(r"\b(?:nothing serious|just a little|under control|no need to worry|it's fine|not dangerous)\b", re.I)
ACCESS_CONDITION = re.compile(r"\b(?:lift|elevator|stairs?|stairway|exit|floor)\b", re.I)
DISTANT_UNCERTAINTY = re.compile(r"\b(?:might|maybe|possibly|unsure)\b.*\b(?:distance|far away|horizon)\b", re.I)

# The first pattern identifies the hazard. The second looks for escalation or human
# exposure in the same or an adjacent statement, without requiring a named location.
CONTEXT: tuple[tuple[Category, str, str], ...] = (
    ("fire", r"\b(?:smok[eiy]|flames|fire|धुआँ|धुआं)(?:\b|$)",
     r"\b(?:thick|dense|black|spreading|fills?|filling|can't see|cannot see|blocked exit|smoke inhalation)\b"),
    ("gas", r"\b(?:gas leak|lpg leak|smell(?:s|ing)? (?:of )?gas|gas smell|suspect(?:ed)? gas leak)\b",
     r"\b(?:inside|indoors|kitchen|apartment|house|room|dizz\w*|hiss\w*|strong)\b"),
    ("electrical", r"\b(?:live wires?|downed power lines?|electrocut\w*|electrical shock|sparking (?:wire|cable))\b",
     r"\b(?:touch\w*|water|people|pedestrians?|sparking|shocked|collapsed)\b"),
    ("infrastructure", r"\b(?:collapsed|caving in|crumbling)\b",
     r"\b(?:building|roof|wall|bridge|floor|debris|people|inside|trapped)\b"),
    ("medical", r"\b(?:breath\w*|bleed\w*|unconscious|chok\w*|seizure|collapsed)\b",
     r"\b(?:cannot|can't|stopped|not breathing|heavy|severe|won't stop|unresponsive|not waking)\b"),
    ("road", r"\b(?:crash\w*|accident|collision|overturned|hit by)\b",
     r"\b(?:trapped|unresponsive|seriously injured|heavy bleed\w*|on fire)\b"),
    ("chemical", r"\b(?:chemical spill|chemical fumes|toxic fumes|chemical release|chemical exposure)\b",
     r"\b(?:breath\w*|chok\w*|people|indoors|burning eyes|collapsed|dizz\w*)\b"),
    ("flood", r"\b(?:flood\w*|waterlogg\w*|floodwater)\b",
     r"\b(?:trapped|swept away|drown\w*|cannot (?:get out|leave)|can't (?:get out|leave))\b"),
    ("earthquake", r"\b(?:earthquake|aftershock|ground (?:is )?shaking)\b",
     r"\b(?:trapped|collapse\w*|falling debris|still shaking|ground is shaking)\b"),
)

DENIED_HAZARD = r"(?:smoke|flames|fire|gas leak|chemical spill|injur\w+|bleeding|live wires?|electric shock|flooding|damage)"
DENIED = re.compile(
    r"\b(?:no (?:signs? of )?|(?:is|are|was|were) no |not seeing |without )"
    r"(?:thick |dense |visible |active |any )?" + DENIED_HAZARD + r"\b"
    r"(?:\s+(?:or|and)\s+(?:visible |active )?" + DENIED_HAZARD + r"\b)*", re.I,
)


def only_nonlive(text: str) -> bool:
    if re.search(r"^\s*(?:fictional|hypothetical|training exercise|drill|roleplay)\b", text, re.I):
        return not bool(re.search(r"\b(?:this is real|not a drill|actual emergency)\b", text, re.I))
    if not NONLIVE.search(text) or PRESENT.search(text):
        return False
    clauses = re.split(r"[.!?;\n]+|\b(?:but|however)\b", text, flags=re.I)
    return not any(not NONLIVE.search(clause) and assess_context(clause) for clause in clauses)


def assess_context(text: str) -> tuple[Category, PolicyPriority, str] | None:
    clauses = re.split(r"[.!?;\n]+|\b(?:but|however)\b", DENIED.sub(" ", text), flags=re.I)
    for category, hazard, escalation in CONTEXT:
        hits = [index for index, line in enumerate(clauses) if re.search(hazard, line, re.I)]
        if not hits:
            continue
        related = [line for index in hits for line in clauses[max(0, index - 1):index + 2]]
        # A negated critical indicator stays negated. Subjective reassurance
        # never provides a reason to lower a positive danger signal.
        related_text = re.sub(
            r"\b(?:no one (?:is )?|nobody (?:is )?|not )(?:trapped|unresponsive|seriously injured|on fire)\b",
            " ", " ".join(related), flags=re.I,
        )
        if re.search(escalation, related_text, re.I):
            return category, "P0", "The report describes a hazard alongside escalation or possible human exposure."
        if category in ("fire", "gas", "electrical", "chemical", "earthquake") and not DISTANT_UNCERTAINTY.search(related_text):
            return category, "P1", "The report describes a hazard that may require prompt action."
    return None


def _rows(source: str, url: str, *actions: str) -> list[Guidance]:
    return [Guidance(text=text, source=source, url=url) for text in actions]


def guidance_for(category: Category, priority: PolicyPriority, mode: str) -> list[Guidance]:
    call = "Call 112 in India as soon as you can do so safely. Give your exact location and describe the danger."
    if priority != "P0":
        call = "If anyone is in immediate danger in India, call 112 from a safe place."
    emergency = _rows("Ministry of Home Affairs · ERSS", ERS, call)
    if mode == "forward":
        return emergency + _rows("NDMA · SACHET", NDMA, "Check the issuing authority before acting on or sharing this warning.")
    if category == "fire":
        return emergency + _rows("London Fire Brigade · Escape from flats", FIRE,
            "Use the stairs if the escape route is clear. Avoid the lift and keep out of dangerous smoke.",
            "If you cannot get out, move away from the smoke into a room you can close off. Tell responders your building, floor and room, and follow their instructions.")
    if category == "flood":
        return emergency + _rows("Ministry of Home Affairs · Urban flood safety", FLOODS,
            "Avoid walking or driving through floodwater. Keep clear of floodwater near electrical equipment.")
    if category == "gas":
        return emergency + _rows("Indian Oil · LPG consumer guidance", "https://www.pmuy.gov.in/docs/Consumer_Guidance.pdf#page=2",
            "Leave the area if you can do so safely. Avoid flames and electrical switches. Call for help from outside.")
    if category in ("road", "medical", "electrical"):
        steps = {
            "road": "Keep yourself clear of traffic. Avoid moving an injured person unless they are in immediate danger. Follow the call handler's instructions.",
            "medical": "Describe whether the person is responsive and breathing normally if you already know. Follow the emergency call handler's first-aid instructions.",
            "electrical": "Stay clear of live wires and water nearby. Avoid touching anyone who may still be in contact with electricity.",
        }
        return emergency + _rows("NHS · First aid", FIRST_AID, steps[category])
    if category in ("earthquake", "infrastructure"):
        steps = {
            "earthquake": "If shaking is happening now, drop, cover and hold on. If indoors, stay inside until the shaking stops.",
            "infrastructure": "Stay clear of visibly damaged structures. If trapped, tell responders your location from where you are and follow their instructions.",
        }
        return emergency + _rows("CDC · Earthquakes and damaged buildings",
                                 "https://www.cdc.gov/earthquakes/safety/stay-safe-during-an-earthquake.html", steps[category])
    if category == "chemical":
        return emergency + _rows("CDC · Chemical emergencies", "https://www.cdc.gov/chemical-emergencies/response/index.html",
            "Stay clear of the spill or fumes. Follow emergency responders' instructions about evacuation or sheltering.")
    if category == "severe_weather":
        return emergency + _rows("NDMA · SACHET", NDMA,
            "Follow local official warnings and shelter instructions for the reported weather hazard.")
    return emergency
