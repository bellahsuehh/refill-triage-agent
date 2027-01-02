"""Double-checks Claude's answer with plain code. There is no AI in this file.

find_problems() looks for anything Claude reported that did not come from the
message or a lookup. emergency_words() searches the message itself, in case
Claude missed an emergency.
"""

import json
import re
from difflib import SequenceMatcher

from pydantic import BaseModel

from refill_agent.reader import Reading, RequestedMedicine

# Sometimes these cause a false alarm, such as "no chest pain". That is safer than missing one.
EMERGENCY_PATTERNS = [
    r"\bchest\b",
    r"\b(can ?not|cant|couldnt|trouble|hard to|hard time|difficulty|struggling to|short of|shortness of) (\w+ )?breath",
    r"\b(faint(ed|ing)?|passed out|passing out|pass out|blacked out|blacking out)\b",
    r"\banaphyla|\bthroat (is |feels )?(closing|tight|swell|swollen)",
    r"\b(lips?|face|tongue) (is |are |feels? |got |getting )?(all |so |very |really )?(puffy|swollen|swelling|swelled)",
    r"\bswollen (lips?|face|tongue|throat)\b",
    r"\b(cant|can ?not|couldnt|unable to|(not|never|havent|hasnt|wasnt|isnt) (been )?able to) (pee|urinate|pass (any )?urine)\b",
    r"\b(been|feel|feeling|acting|getting|suddenly) (\w+ )?(confused|disoriented)\b(?! (about|by|on|over|with|which|why|how|if|whether|what|when))",
    r"\bsuicid|\bself ?harm|\b(kill|hurt|harm|cut)(ing|ting)? myself\b|\bend (my life|it all)\b|\b(dont|do not) want to (live|be alive)\b",
]


class Lookup(BaseModel):
    """One lookup Claude chose, and what it found."""

    tool: str
    inputs: dict
    found: str


def emergency_words(message: str) -> list[str]:
    """Emergency words in the message itself, whatever Claude reported."""
    text = simplify(message)
    return [match.group() for pattern in EMERGENCY_PATTERNS if (match := re.search(pattern, text))]


def find_problems(message: str, reading: Reading, lookups: list[Lookup]) -> list[str]:
    """Everything in Claude's answer that we can't trace to the message or a lookup."""
    problems = [
        f'The symptom quote "{symptom.quote}" is not in the message'
        for symptom in reading.symptoms
        if not is_quoted(symptom.quote, message)
    ]
    named = {medicine.drug.lower() for medicine in reading.medicines if medicine.drug}
    wants_all = bool(re.search(r"\b(both|all|each)\b", simplify(message)))
    for medicine in reading.medicines:
        problems += check_medicine(message, medicine, lookups, named if wants_all else set())
    return problems


def check_medicine(
    message: str, medicine: RequestedMedicine, lookups: list[Lookup], asked_for_all: set[str]
) -> list[str]:
    """asked_for_all holds every medicine Claude named, if the patient said "both" or "all"."""
    problems = []
    number = re.search(r"[\d.]+", medicine.strength or "")
    if medicine.strength and (not number or number.group() not in re.findall(r"\d+(?:\.\d+)?", message)):
        problems.append(f'The strength "{medicine.strength}" is not in the message')

    if medicine.stopped and not is_quoted(medicine.stopped.quote, message):
        problems.append(f'The quote about stopping "{medicine.stopped.quote}" is not in the message')

    drug = medicine.drug
    if drug is None or is_named(drug, message):
        return problems
    guess = None
    for lookup in lookups:
        found = json_or_none(lookup.found)
        if lookup.tool == "look_up_drug_name" and isinstance(found, dict):
            # Only counts if the name Claude looked up was the patient's own word.
            if same(found.get("generic"), drug) and is_named(str(lookup.inputs.get("name", "")), message):
                return problems
        if lookup.tool == "see_past_requests" and isinstance(found, list):
            if any(same(item["drug"], drug) for item in found):
                return problems
        if lookup.tool == "see_prescriptions" and isinstance(found, list):
            uses = [item["used_for"] for item in found if same(item["drug"], drug)]
            same_use = {item["drug"].lower() for item in found if uses and item["used_for"] == uses[0]}
            if uses and (len(same_use) == 1 or same_use <= asked_for_all):
                return problems
            if uses:
                guess = f'"{drug}" is a guess: more than one medicine on the record treats {uses[0]}'
    return [*problems, guess or f'The medicine "{drug}" did not come from the message or a lookup']


def is_quoted(quote: str, message: str) -> bool:
    return bool(simplify(quote)) and simplify(quote) in simplify(message)


def is_named(drug: str, message: str) -> bool:
    """True if the message names the drug, allowing for small spelling mistakes."""
    wanted = simplify(drug)
    words = simplify(message).split()
    size = len(wanted.split())
    phrases = [" ".join(words[i : i + size]) for i in range(len(words) - size + 1)]
    return bool(wanted) and any(SequenceMatcher(None, wanted, phrase).ratio() >= 0.8 for phrase in phrases)


def same(first: str | None, second: str) -> bool:
    return first is not None and first.lower() == second.strip().lower()


def simplify(text: str) -> str:
    """Lowercase, with apostrophes removed and other punctuation turned into spaces."""
    text = re.sub(r"['’‘`]", "", text.lower())
    return " ".join(re.sub(r"[^a-z0-9.]+|\.(?!\d)", " ", text).split())


def json_or_none(text: str):
    try:
        return json.loads(text)
    except ValueError:
        return None
