"""The refill rules from docs/RULES.md, as code. There is no AI in this file.

decide() takes the facts from one message and gives each medicine one of the
five results, with the reasons. Some reasons, such as an emergency symptom,
hold every medicine in the message. Each rule keeps its name from RULES.md.
"""

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel

from refill_agent.records import Patient, Prescription, Records

TOO_EARLY_DAYS = 7  # C3: more days left than this is too early


class Result(StrEnum):
    URGENT = "urgent"
    REVIEW = "review"
    INFO = "info"
    ROUTINE = "routine"
    PHARMACY = "pharmacy"


# The first letter of a rule's name says which result it leads to.
# The order matters: if several rules apply, the first result here wins.
RESULT_FOR_LETTER = {
    "U": Result.URGENT,
    "C": Result.REVIEW,
    "M": Result.INFO,
    "R": Result.ROUTINE,
    "P": Result.PHARMACY,
}


STOPPED_BECAUSE = {  # C11
    "symptoms": "Stopped taking it because of symptoms",
    "choice": "Stopped taking it because they forgot or chose to",
    "unclear": "Stopped taking it, and the reason isn't clear",
}


class Stopped(BaseModel):
    """The patient stopped taking a medicine. What staff do first depends on why."""

    quote: str
    reason: Literal["symptoms", "choice", "unclear"]


class DrugRequest(BaseModel):
    """One medicine the patient asked for, by name or by what it treats."""

    drug: str | None = None
    used_for: str | None = None
    strength: str | None = None
    says_out: bool = False
    wants_change: bool = False
    not_working: bool = False
    stopped: Stopped | None = None


class MessageFacts(BaseModel):
    """What one message says. In Stage 3, the AI will fill this in."""

    from_name: str
    from_date_of_birth: date | None = None
    requests: list[DrugRequest] = []
    emergency_symptom: bool = False
    other_symptom: bool = False
    system_problem: bool = False


class Reason(BaseModel):
    rule: str
    text: str


class MedicineDecision(BaseModel):
    """Where one medicine goes."""

    medicine: str
    result: Result
    reasons: list[Reason]
    high_priority: bool = False
    early: bool = False


class Decision(BaseModel):
    """Where the whole message sits in the staff list, with one line per medicine."""

    result: Result
    message_reasons: list[Reason]  # these hold every medicine in the message
    medicines: list[MedicineDecision]

    @property
    def high_priority(self) -> bool:
        return any(medicine.high_priority for medicine in self.medicines)

    @property
    def rules(self) -> list[str]:
        reasons = self.message_reasons + [r for medicine in self.medicines for r in medicine.reasons]
        return sorted({reason.rule for reason in reasons})


def decide(facts: MessageFacts, records: Records) -> Decision:
    message_reasons = check_message(facts)

    patients = records.find_patients(facts.from_name, facts.from_date_of_birth)
    patient = patients[0] if len(patients) == 1 else None
    if patient is None:
        missing = facts.from_date_of_birth is None
        text = "No birth date was given" if missing else f"{len(patients)} patients match this name and birth date"
        message_reasons.append(Reason(rule="M1", text=text))
    else:
        message_reasons += check_appointment(patient, records.today)

    medicines = [decide_medicine(request, patient, message_reasons, records.today) for request in facts.requests]

    # The message sits in the list by its most serious result.
    results = [medicine.result for medicine in medicines]
    if message_reasons:
        results.append(highest_result(message_reasons))
    return Decision(result=most_serious(results), message_reasons=message_reasons, medicines=medicines)


def decide_medicine(
    request: DrugRequest, patient: Patient | None, message_reasons: list[Reason], today: date
) -> MedicineDecision:
    """Decide one medicine. Anything in message_reasons holds it too."""
    reasons = check_request(request)
    prescription = None
    if patient is not None:
        found = find_prescriptions(request, patient)
        if len(found) == 1:
            prescription = found[0]
            reasons += check_prescription(prescription, today)
        else:
            reasons.append(explain_no_match(request, found))

    # P1 and R1 only count when nothing else applies to this medicine or the message.
    early = False
    if prescription and not reasons and not message_reasons:
        if prescription.has_valid_refills(today):
            early = prescription.days_left(today) > TOO_EARLY_DAYS
            reasons.append(Reason(rule="P1", text="Valid refills remain"))
        else:
            reasons.append(Reason(rule="R1", text="Needs a renewal, all checks passed"))

    return MedicineDecision(
        medicine=prescription.drug if prescription else request.drug or request.used_for or "not named",
        result=highest_result(reasons + message_reasons),
        reasons=reasons,
        high_priority=any(reason.rule == "C6" for reason in reasons),
        early=early,
    )


def check_message(facts: MessageFacts) -> list[Reason]:
    """Rules about the whole message. They work even if we can't find the patient."""
    return reasons_for([
        (facts.emergency_symptom, "U1", "Mentions an emergency symptom"),
        (facts.other_symptom, "C1", "Mentions a symptom or side effect"),
        (facts.system_problem, "C9", "The system could not read this message reliably"),
        (not facts.requests, "M2", "No medicine is named"),
    ])


def check_request(request: DrugRequest) -> list[Reason]:
    """Rules about what the patient said about one medicine."""
    stopped = request.stopped
    return reasons_for([
        (request.says_out, "C6", "Says they are out of it"),
        (request.wants_change, "C8", "Wants a different dose or drug"),
        (request.not_working, "C10", "Says it isn't working"),
        (stopped is not None, "C11", STOPPED_BECAUSE[stopped.reason] if stopped else ""),
    ])


def reasons_for(checks: list[tuple[bool, str, str]]) -> list[Reason]:
    return [Reason(rule=rule, text=text) for applies, rule, text in checks if applies]


def check_appointment(patient: Patient, today: date) -> list[Reason]:
    last = patient.last_appointment
    if last is None or last > today:
        return [Reason(rule="C9", text="Last appointment date is missing or wrong")]
    if last < one_year_before(today):
        return [Reason(rule="C4", text=f"Last appointment was {last}, more than 12 months ago")]
    return []


def check_prescription(prescription: Prescription, today: date) -> list[Reason]:
    days_left = prescription.days_left(today)
    valid_refills = prescription.has_valid_refills(today)
    reasons = []

    if prescription.controlled is None or days_left is None or valid_refills is None:
        reasons.append(Reason(rule="C9", text="The record is missing something we need"))
    if prescription.controlled:
        reasons.append(Reason(rule="C2", text="Controlled drug"))
    if days_left is not None and days_left > TOO_EARLY_DAYS and valid_refills is False:
        reasons.append(Reason(rule="C3", text=f"{days_left} days left and no valid refills"))
    if prescription.lab and prescription.lab.is_overdue(today):
        reasons.append(Reason(rule="C5", text=f"{prescription.lab.name} test is missing or too old"))
    if days_left == 0:
        reasons.append(Reason(rule="C6", text="0 days left"))
    return reasons


def find_prescriptions(request: DrugRequest, patient: Patient) -> list[Prescription]:
    """The patient's prescriptions that fit the request."""
    return [
        prescription
        for prescription in patient.prescriptions
        if (request.drug or request.used_for)
        and same(request.drug, prescription.drug)
        and same(request.used_for, prescription.used_for)
        and same(request.strength, prescription.strength)
    ]


def same(asked: str | None, on_record: str) -> bool:
    """True if the texts match, ignoring capitals and spaces, or if nothing was asked."""
    if asked is None:
        return True
    return asked.replace(" ", "").lower() == on_record.replace(" ", "").lower()


def explain_no_match(request: DrugRequest, found: list[Prescription]) -> Reason:
    if request.drug and not found:
        return Reason(rule="C7", text="This drug or dose is not on the active list")
    return Reason(rule="M2", text=f"Can't tell which medicine: {len(found)} prescriptions fit")


def highest_result(reasons: list[Reason]) -> Result:
    return most_serious([RESULT_FOR_LETTER[reason.rule[0]] for reason in reasons])


def most_serious(results: list[Result]) -> Result:
    return min(results, key=list(Result).index)


def one_year_before(today: date) -> date:
    try:
        return today.replace(year=today.year - 1)
    except ValueError:  # February 29 has no match in a normal year
        return today.replace(year=today.year - 1, day=28)
