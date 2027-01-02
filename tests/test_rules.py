"""Checks the rules against the 20 practice answers and the exact cut-offs.

There is no AI yet, so the facts in each message are written by hand below.
"""

import csv
from datetime import date, timedelta
from pathlib import Path

import pytest

from refill_agent.records import Lab, Patient, Prescription, Records, load_records
from refill_agent.rules import DrugRequest, MessageFacts, Stopped, decide

DATA = Path(__file__).parent.parent / "data"
TODAY = date(2026, 12, 15)


def read_csv(name):
    with open(DATA / name, newline="") as file:
        return {row["message_id"]: row for row in csv.DictReader(file)}


MESSAGES = read_csv("practice_messages.csv")
ANSWERS = read_csv("practice_answers.csv")


def drug(name, strength=None, **said):
    return DrugRequest(drug=name, strength=strength, **said)


def treats(use):
    return DrugRequest(used_for=use)


# What each practice message says, read by a person.
FACTS = {
    "M01": dict(requests=[drug("lisinopril")]),
    "M02": dict(requests=[drug("atorvastatin", "20 mg")]),
    "M03": dict(requests=[drug("metformin", "500 mg")], other_symptom=True),
    "M04": dict(requests=[treats("blood pressure")]),
    "M05": dict(requests=[drug("alprazolam")]),
    "M06": dict(requests=[drug("methylphenidate", "20 mg")]),
    "M07": dict(requests=[treats("thyroid")]),
    "M08": dict(requests=[drug("montelukast")]),
    "M09": dict(requests=[drug("atorvastatin", "40 mg")]),
    "M10": dict(requests=[drug("lisinopril", "20 mg")]),
    "M11": dict(requests=[drug("warfarin", "5 mg")]),
    "M12": dict(requests=[]),
    "M13": dict(requests=[treats("allergies")]),
    "M14": dict(requests=[drug("losartan"), drug("levothyroxine")]),
    "M15": dict(requests=[drug("amlodipine", says_out=True)]),
    "M16": dict(requests=[drug("atorvastatin")], emergency_symptom=True, other_symptom=True),
    "M17": dict(requests=[drug("levothyroxine", wants_change=True)]),
    "M18": dict(requests=[drug("lisinopril", not_working=True)]),
    "M19": dict(requests=[drug("ozempic")]),
    "M20": dict(requests=[treats("allergies")], emergency_symptom=True),
}


def test_every_message_has_facts_and_an_answer():
    assert len(MESSAGES) == 20
    assert MESSAGES.keys() == ANSWERS.keys() == FACTS.keys()


@pytest.mark.parametrize("message_id", FACTS)
def test_practice_message(message_id):
    message, answer = MESSAGES[message_id], ANSWERS[message_id]
    facts = MessageFacts(
        from_name=message["from_name"],
        from_date_of_birth=message["from_date_of_birth"] or None,
        **FACTS[message_id],
    )
    decision = decide(facts, load_records())
    assert decision.result == answer["result"]
    assert decision.rules == sorted(answer["rules"].split())
    assert decision.high_priority == (answer["high_priority"] == "yes")
    if answer["medicine_results"]:
        split = "; ".join(f"{m.medicine}: {m.result}" for m in decision.medicines)
        assert split == answer["medicine_results"]


# --- Exact cut-offs, using one made-up patient we can adjust ---


def run(born=date(1980, 1, 1), days_left=5, last_appointment=date(2026, 8, 1), request=None, message=None, **changes):
    """Decide for a routine patient, with only the named details changed."""
    details = dict(
        drug="lisinopril", strength="10 mg", used_for="blood pressure", controlled=False,
        last_filled=TODAY - timedelta(days=30 - days_left), days_supplied=30,
        refills_left=0, expires=date(2027, 6, 30),
    )
    patient = Patient(
        patient_id="T1", name="Test Person", date_of_birth=date(1980, 1, 1),
        last_appointment=last_appointment, pharmacy="CVS",
        prescriptions=[Prescription(**(details | changes))],
    )
    facts = MessageFacts(from_name="Test Person", from_date_of_birth=born, requests=[request or drug("lisinopril")], **(message or {}))
    return decide(facts, Records(today=TODAY, patients=[patient]))


def test_the_starting_patient_is_routine():
    assert run().rules == ["R1"]


@pytest.mark.parametrize("days_left, rule", [(0, "C6"), (1, "R1"), (7, "R1"), (8, "C3")])
def test_days_left_cutoffs(days_left, rule):
    assert run(days_left=days_left).rules == [rule]


@pytest.mark.parametrize("days_left, early", [(7, False), (8, True)])
def test_early_with_refills_goes_to_pharmacy(days_left, early):
    decision = run(days_left=days_left, refills_left=1)
    assert decision.result == "pharmacy"
    assert decision.medicines[0].early == early


@pytest.mark.parametrize("last_seen, rule", [(date(2025, 12, 15), "R1"), (date(2025, 12, 14), "C4")])
def test_appointment_cutoff(last_seen, rule):
    assert run(last_appointment=last_seen).rules == [rule]


@pytest.mark.parametrize("days_ago, rule", [(30, "R1"), (31, "C5")])
def test_lab_cutoff(days_ago, rule):
    lab = Lab(name="INR", required_within_days=30, last_done=TODAY - timedelta(days=days_ago))
    assert run(lab=lab).rules == [rule]


def test_missing_lab_goes_to_review():
    assert run(lab=Lab(name="INR", required_within_days=30)).rules == ["C5"]


@pytest.mark.parametrize("expires, rule", [(TODAY, "P1"), (TODAY - timedelta(days=1), "R1")])
def test_refills_stop_counting_after_the_prescription_expires(expires, rule):
    assert run(refills_left=2, expires=expires).rules == [rule]


# --- Safety: refills never outrank a reason for review, and gaps are never guessed ---


@pytest.mark.parametrize("changes, rule", [
    (dict(controlled=True), "C2"),
    (dict(days_left=0), "C6"),
    (dict(last_appointment=date(2025, 1, 1)), "C4"),
    (dict(message=dict(other_symptom=True)), "C1"),
    (dict(message=dict(system_problem=True)), "C9"),
])
def test_review_beats_remaining_refills(changes, rule):
    decision = run(refills_left=3, **changes)
    assert decision.result == "review"
    assert rule in decision.rules


@pytest.mark.parametrize("reason", ["symptoms", "choice", "unclear"])
@pytest.mark.parametrize("refills", [0, 2])
def test_a_stopped_medicine_goes_to_a_person_even_with_refills(reason, refills):
    decision = run(refills_left=refills, request=drug("lisinopril", stopped=Stopped(quote="i stopped", reason=reason)))
    assert decision.result == "review"
    assert decision.rules == ["C11"]


@pytest.mark.parametrize("missing", ["controlled", "last_filled", "days_supplied", "refills_left", "expires", "last_appointment"])
def test_missing_record_details_go_to_review(missing):
    assert run(**{missing: None}).rules == ["C9"]


def test_a_fill_date_in_the_future_goes_to_review():
    assert run(last_filled=TODAY + timedelta(days=1)).rules == ["C9"]


def test_wrong_strength_goes_to_review():
    assert run(request=drug("lisinopril", "40 mg")).rules == ["C7"]


def test_urgent_wins_and_keeps_the_other_reasons():
    decision = run(controlled=True, message=dict(emergency_symptom=True))
    assert decision.result == "urgent"
    assert decision.medicines[0].result == "urgent"
    assert decision.rules == ["C2", "U1"]


@pytest.mark.parametrize("born", [None, date(1980, 1, 2)])
def test_name_and_birth_date_must_both_match(born):
    decision = run(born=born)
    assert decision.result == "info"
    assert decision.rules == ["M1"]


def test_an_emergency_is_urgent_without_a_birth_date():
    assert run(born=None, message=dict(emergency_symptom=True)).result == "urgent"


# --- Two medicines in one message: each gets its own result ---


def run_two(first=None, second=None, says=None, last_appointment=date(2026, 8, 1), name="Test Person", **message):
    """Losartan needs a routine renewal and levothyroxine has refills, unless changed."""
    usual = dict(
        strength="50 mg", controlled=False, last_filled=TODAY - timedelta(days=25),
        days_supplied=30, expires=date(2027, 6, 30),
    )
    losartan = dict(drug="losartan", used_for="blood pressure", refills_left=0)
    levothyroxine = dict(drug="levothyroxine", used_for="thyroid", refills_left=2)
    patient = Patient(
        patient_id="T2", name="Test Person", date_of_birth=date(1980, 1, 1),
        last_appointment=last_appointment, pharmacy="CVS",
        prescriptions=[
            Prescription(**(usual | losartan | (first or {}))),
            Prescription(**(usual | levothyroxine | (second or {}))),
        ],
    )
    requests = [drug("losartan", **(says or {})), drug("levothyroxine")]
    decision = decide(MessageFacts(from_name=name, from_date_of_birth=date(1980, 1, 1), requests=requests, **message), Records(today=TODAY, patients=[patient]))
    return decision, [medicine.result for medicine in decision.medicines]


def test_a_needed_renewal_is_not_hidden_by_the_other_medicines_refills():
    decision, medicines = run_two()
    assert medicines == ["routine", "pharmacy"]
    assert decision.result == "routine"


@pytest.mark.parametrize("change", [
    dict(first=dict(controlled=True)),
    dict(first=dict(last_filled=TODAY)),
    dict(says=dict(says_out=True)),
    dict(says=dict(wants_change=True)),
    dict(says=dict(not_working=True)),
    dict(says=dict(stopped=Stopped(quote="i stopped", reason="choice"))),
])
def test_a_problem_with_one_medicine_holds_only_that_medicine(change):
    decision, medicines = run_two(**change)
    assert medicines == ["review", "pharmacy"]
    assert decision.result == "review"


@pytest.mark.parametrize("change, result", [
    (dict(emergency_symptom=True), "urgent"),
    (dict(other_symptom=True), "review"),
    (dict(last_appointment=date(2025, 1, 1)), "review"),
    (dict(name="Someone Else"), "info"),
])
def test_a_problem_with_the_patient_holds_both_medicines(change, result):
    decision, medicines = run_two(**change)
    assert medicines == [result, result]
    assert decision.result == result
