"""Checks drafts and the activity log with pretend replies, so these tests are free."""

import json
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from refill_agent.drafts import draft_reply, points_to_make, unsafe
from refill_agent.reader import Reading
from refill_agent.records import load_records
from refill_agent.rules import DrugRequest, MessageFacts, decide
from refill_agent.triage import triage

RECORDS = load_records()
USAGE = SimpleNamespace(input_tokens=1000, output_tokens=100)


class PretendClaude:
    """Fills in the form with parse() and writes a draft with create()."""

    def __init__(self, draft="Hi, thank you for your message.", form=None, stop_reason="end_turn", error=None):
        self.draft, self.form, self.stop_reason, self.error = draft, form, stop_reason, error
        self.messages, self.sent = self, []

    def parse(self, **sent):
        return SimpleNamespace(stop_reason="end_turn", content=[], parsed_output=self.form, usage=USAGE)

    def create(self, **sent):
        self.sent.append(sent)
        if self.error:
            raise self.error
        return SimpleNamespace(
            stop_reason=self.stop_reason, content=[SimpleNamespace(type="text", text=self.draft)], usage=USAGE
        )


BORN = {patient.name: patient.date_of_birth for patient in RECORDS.patients}


def facts(name, *requests, **said):
    said = {"from_date_of_birth": BORN[name]} | said
    return MessageFacts(from_name=name, requests=[DrugRequest(**request) for request in requests], **said)


def points(known, message="refill please"):
    return " ".join(points_to_make(message, known, decide(known, RECORDS), RECORDS))


def draft(client, known, message="refill please"):
    return draft_reply(client, RECORDS, message, known, decide(known, RECORDS))


@pytest.mark.parametrize("known, message, expected", [
    (facts("Tom Becker", dict(used_for="blood pressure")), "my bp pill", "name if you have it"),
    (facts("Tom Becker"), "my meds", "name if you have it"),
    (facts("Denise Okafor", dict(used_for="overactive bladder")), "my bladder med", "here or somewhere else prescribed this"),
    (facts("James Lee", from_date_of_birth=None), "my meds", "full name and date of birth"),
    (facts("Maria Santos", dict(drug="lisinopril")), "my lisinopril", "working on your request for lisinopril"),
    (facts("Robert Hayes", dict(drug="atorvastatin")), "my atorvastatin", "contact your pharmacy about your refill of atorvastatin"),
    (facts("Carlos Mendez", dict(drug="montelukast")), "my montelukast", "insurance might not cover"),
    (facts("Tom Becker", dict(drug="oxycodone")), "refill oxycodone", "We received your request about oxycodone. Our care team needs to review it"),
    (facts("Victor Nguyen", dict(drug="sildenafil", wants_change=True)), "switch sildenafil", "your request to change your medicine."),
    (facts("Paul Jensen", dict(drug="tamsulosin"), other_symptom=True), "tamsulosin, blood in urine", "call you at the number we have on file"),
    (facts("Paul Jensen", dict(drug="tamsulosin", stopped=dict(quote="made me dizzy", reason="symptoms"))), "tamsulosin", "will call you"),
    (facts("James Lee", dict(drug="tamsulosin"), other_symptom=True, from_date_of_birth=None), "tamsulosin", "best phone number"),
])
def test_points_fit_the_result(known, message, expected):
    assert expected in points(known, message)


@pytest.mark.parametrize("known, secrets", [
    (facts("Tom Becker", dict(used_for="blood pressure")), ["amlodipine", "losartan"]),
    (facts("Linda Park", dict(drug="levothyroxine")), ["levothyroxine"]),
    (facts("Robert Hayes", dict(drug="atorvastatin")), ["atorvastatin", "Walgreens", "remain"]),
])
def test_record_details_never_reach_the_draft(known, secrets):
    client = PretendClaude()
    result = draft(client, known, message="my usual pill")
    for secret in secrets:
        assert secret not in str(client.sent)
        assert secret not in result.reply


@pytest.mark.parametrize("known, message", [
    (facts("Tom Becker", dict(drug="oxycodone")), "oxycodone"),
    (facts("Maria Santos", dict(drug="lisinopril"), dict(drug="hydrochlorothiazide")), "lisinopril and hydrochlorothiazide"),
    (facts("Paul Jensen", dict(drug="tamsulosin"), other_symptom=True), "tamsulosin"),
    (facts("Victor Nguyen", dict(drug="sildenafil", wants_change=True)), "sildenafil"),
])
def test_review_replies_never_sound_like_a_yes(known, message):
    assert decide(known, RECORDS).result == "review"
    assert "working on" not in points(known, message)
    result = draft(PretendClaude("Hi, our team is working on your request."), known, message)
    assert result.written_by == "standard wording"
    assert "working on" not in result.reply


def test_two_medicines_in_review_read_naturally():
    both = facts("Maria Santos", dict(drug="lisinopril"), dict(drug="hydrochlorothiazide"))
    assert "about lisinopril and hydrochlorothiazide." in points(both, "lisinopril and hydrochlorothiazide")


def test_telling_a_patient_to_change_medicine_is_still_blocked():
    assert unsafe("Hi, please change your medicine.", "switch")
    assert unsafe("Hi, we received your request to change your medicine.", "switch") is None


def test_a_reply_about_a_symptom_leaves_out_the_refill_and_the_number():
    paul = facts("Paul Jensen", dict(drug="tamsulosin"), other_symptom=True)
    said = points(paul, "tamsulosin, blood in urine")
    assert "tamsulosin" not in said and "blood" not in said and "555" not in said


def test_staff_see_the_record_details():
    tom = draft(PretendClaude(), facts("Tom Becker", dict(used_for="blood pressure")))
    assert tom.for_staff_only == ["Could be: amlodipine 5 mg or losartan 50 mg"]
    assert "Verify the patient" in tom.staff_note
    robert = draft(PretendClaude(), facts("Robert Hayes", dict(drug="atorvastatin")))
    assert robert.for_staff_only == ["atorvastatin: refills remain at Walgreens, Oak Ave"]


def test_staff_see_when_nothing_is_on_file():
    denise = draft(PretendClaude(), facts("Denise Okafor", dict(used_for="overactive bladder")))
    assert denise.for_staff_only == ["Nothing on file for overactive bladder"]


def test_staff_see_no_record_details_without_a_birth_date():
    unclear = facts("Tom Becker", dict(used_for="blood pressure"), from_date_of_birth=None)
    assert draft(PretendClaude(), unclear).for_staff_only == []


@pytest.mark.parametrize("known, note", [
    (facts("Robert Hayes", dict(drug="atorvastatin"), emergency_symptom=True), "Call this patient now"),
    (facts("Robert Hayes", system_problem=True), "read it yourself"),
])
def test_no_draft_for_urgent_or_unreadable_messages(known, note):
    client = PretendClaude()
    result = draft(client, known)
    assert note in result.staff_note
    assert result.reply is None
    assert client.sent == []


def test_a_safe_draft_is_used():
    result = draft(PretendClaude("Hi, our team is reviewing your request."), facts("Aisha Rahman", dict(drug="alprazolam")))
    assert result.written_by == "AI"
    assert result.reply == "Hi, our team is reviewing your request."


@pytest.mark.parametrize("client", [
    PretendClaude("Hi, your refill is approved."),
    PretendClaude("Hi, we'll send it today."),
    PretendClaude("Hi, we’ll refill it."),
    PretendClaude("Hi, it's normal to feel that way."),
    PretendClaude("Hi, your refill will be ready soon."),
    PretendClaude("Hi, stop taking it until we call."),
    PretendClaude("Hi, we are reviewing your warfarin."),
    PretendClaude("Hi, we are working on it. [Staff note: the patient reports blood.]"),
    PretendClaude(""),
    PretendClaude(stop_reason="max_tokens"),
    PretendClaude(error=anthropic.APIConnectionError(request=httpx2.Request("POST", "https://example.test"))),
])
def test_unsafe_or_failed_drafts_use_standard_wording(client):
    result = draft(client, facts("Aisha Rahman", dict(drug="alprazolam")))
    assert result.written_by == "standard wording"
    assert result.problem
    assert result.reply == (
        "Hi, thank you for your message. We received your request about your medicine. "
        "Our care team needs to review it before we can decide on next steps."
    )


def test_all_standard_wording_passes_its_own_safety_check():
    for name, requests, message in [
        ("Tom Becker", [dict(used_for="blood pressure")], "my bp pill"), ("James Lee", [], "my meds"),
        ("Maria Santos", [dict(drug="lisinopril")], "lisinopril"), ("Carlos Mendez", [dict(drug="montelukast")], "montelukast"),
        ("Aisha Rahman", [dict(drug="alprazolam")], "xanax"),
        ("Victor Nguyen", [dict(drug="sildenafil", wants_change=True)], "switch sildenafil"),
    ]:
        known = facts(name, *requests)
        for known in (known, known.model_copy(update={"other_symptom": True})):
            in_review = decide(known, RECORDS).result == "review"
            assert unsafe(points(known, message), message, in_review) is None


def test_the_log_records_the_run_without_the_name(tmp_path):
    medicine = dict(drug="lisinopril", used_for=None, strength=None, says_out=False, wants_change=False, not_working=False, stopped=None)
    client = PretendClaude(form=Reading(medicines=[medicine], symptoms=[]))
    log = tmp_path / "logs" / "activity.jsonl"
    for _ in range(2):
        triage(client, RECORDS, "M01", "refill my lisinopril", "Maria Santos", BORN["Maria Santos"], log_file=log)
    lines = log.read_text().splitlines()
    entry = json.loads(lines[0])
    assert len(lines) == 2
    assert entry["result"] == "routine"
    assert entry["medicines"][0]["reasons"][0]["rule"] == "R1"
    assert entry["cost_dollars"] == pytest.approx(0.006)
    assert "Santos" not in lines[0]
