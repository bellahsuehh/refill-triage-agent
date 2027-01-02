"""Checks the double-check step. There is no AI in it, so these tests are free."""

import csv
import json
from pathlib import Path

import pytest

from refill_agent.reader import Reading
from refill_agent.verify import Lookup, emergency_words, find_problems

DATA = Path(__file__).parent.parent / "data"
TWO_FOR_PRESSURE = [
    dict(drug="amlodipine", strength="5 mg", used_for="blood pressure"),
    dict(drug="losartan", strength="50 mg", used_for="blood pressure"),
]
ONE_FOR_THYROID = [dict(drug="levothyroxine", strength="50 mcg", used_for="thyroid")]


def problems(message, drug=None, strength=None, quote=None, lookups=()):
    medicine = dict(drug=drug, used_for=None, strength=strength, says_out=False, wants_change=False, not_working=False, stopped=None)
    symptoms = [dict(quote=quote, emergency=False)] if quote is not None else []
    return find_problems(message, Reading(medicines=[medicine], symptoms=symptoms), list(lookups))


def looked_up(tool, found, **inputs):
    return Lookup(tool=tool, inputs=inputs, found=json.dumps(found))


@pytest.mark.parametrize("message, details", [
    ("need my lisinopril", dict(drug="lisinopril")),
    ("need my lisinoprl pls", dict(drug="lisinopril")),
    ("my meds", dict()),
    ("lisinopril 20", dict(drug="lisinopril", strength="20 mg")),
    ("xanax 0.5mg", dict(drug="Xanax", strength="0.5 mg")),
    ("xanax. I can’t sleep!", dict(drug="Xanax", quote="I can't sleep")),
    ("my thyroid meds", dict(drug="levothyroxine", lookups=[looked_up("see_prescriptions", ONE_FOR_THYROID)])),
    ("refill cozaar", dict(drug="losartan", lookups=[
        looked_up("look_up_drug_name", dict(brand="Cozaar", generic="losartan", used_for="blood pressure"), name="cozaar")])),
    ("refill cozaar", dict(drug="losartan", lookups=[
        looked_up("see_prescriptions", TWO_FOR_PRESSURE),
        looked_up("look_up_drug_name", dict(brand="Cozaar", generic="losartan", used_for="blood pressure"), name="cozaar")])),
    ("same as last time", dict(drug="losartan", lookups=[looked_up("see_past_requests", [dict(drug="losartan")])])),
])
def test_good_answers_pass(message, details):
    assert problems(message, **details) == []


@pytest.mark.parametrize("message, details, problem", [
    ("need my lisinopril", dict(drug="warfarin"), "did not come from"),
    ("need my lisinopril", dict(drug="lisinopril", strength="40 mg"), "strength"),
    ("need my lisinopril 20", dict(drug="lisinopril", strength="2 mg"), "strength"),
    ("need my lisinopril", dict(drug="lisinopril", quote="I feel dizzy"), "quote"),
    ("need my lisinopril", dict(drug="lisinopril", quote=""), "quote"),
    ("my bp pill", dict(drug="losartan", lookups=[looked_up("see_prescriptions", TWO_FOR_PRESSURE)]), "guess"),
    ("my bp pill", dict(drug="losartan", lookups=[
        looked_up("look_up_drug_name", dict(brand="Cozaar", generic="losartan", used_for="blood pressure"), name="losartan")]), "did not come from"),
])
def test_bad_answers_are_caught(message, details, problem):
    found = problems(message, **details)
    assert len(found) == 1
    assert problem in found[0]


@pytest.mark.parametrize("message, named, allowed", [
    ("both of my blood pressure medicines", ["amlodipine", "losartan"], True),
    ("all my bp pills", ["amlodipine", "losartan"], True),
    ("both of my blood pressure medicines", ["losartan"], False),
    ("my blood pressure medicine", ["amlodipine", "losartan"], False),
])
def test_naming_two_medicines_is_a_guess_unless_the_patient_asked_for_both(message, named, allowed):
    blank = dict(used_for=None, strength=None, says_out=False, wants_change=False, not_working=False, stopped=None)
    reading = Reading(medicines=[dict(drug=drug) | blank for drug in named], symptoms=[])
    found = find_problems(message, reading, [looked_up("see_prescriptions", TWO_FOR_PRESSURE)])
    assert (found == []) == allowed


@pytest.mark.parametrize("message", [
    "my chest has been tight", "having CHEST pain", "I can't breathe", "cant really breathe", "trouble breathing",
    "short of breath", "I fainted today", "i passed out", "my lips are puffy", "my face is swollen", "tongue swelling up",
    "my throat is closing", "I can't pee", "haven't been able to urinate", "ive been really confused", "feeling confused today", "I want to hurt myself", "feeling suicidal", "I don’t want to live",
])
def test_emergency_words_are_found(message):
    assert emergency_words(message)


@pytest.mark.parametrize("message", [
    "need my lisinopril", "I feel dizzy", "cant sleep", "my ankles are swollen", "hard to start peeing", "been confused about my refills", "im confused, which pill is it", "burning when I pee", "take a breath, no rush",
])
def test_other_messages_do_not_raise_an_alarm(message):
    assert not emergency_words(message)


def test_practice_messages_raise_an_alarm_only_when_urgent():
    def read(name):
        with open(DATA / name, newline="") as file:
            return {row["message_id"]: row for row in csv.DictReader(file)}

    alarms = {key for key, row in read("practice_messages.csv").items() if emergency_words(row["message"])}
    assert alarms == {key for key, row in read("practice_answers.csv").items() if row["result"] == "urgent"}


@pytest.mark.parametrize("quote, found", [("I've stopped taking it", True), ("it made me sick", False), ("", False)])
def test_the_quote_about_stopping_must_be_in_the_message(quote, found):
    medicine = dict(
        drug="lisinopril", used_for=None, strength=None, says_out=False, wants_change=False, not_working=False,
        stopped=dict(quote=quote, reason="unclear"),
    )
    reading = Reading(medicines=[medicine], symptoms=[])
    assert (find_problems("Ive stopped taking it, refill lisinopril", reading, []) == []) == found
