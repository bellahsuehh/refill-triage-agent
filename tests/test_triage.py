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


def facts(name, *requests, **said):
    return MessageFacts(from_name=name, requests=[DrugRequest(**request) for request in requests], **said)


def points(known):
    return " ".join(points_to_make(known, decide(known, RECORDS), RECORDS))


def draft(client, known, message="refill please"):
    return draft_reply(client, RECORDS, message, known, decide(known, RECORDS))


@pytest.mark.parametrize("known, expected", [
    (facts("Tom Becker", dict(used_for="blood pressure")), "amlodipine, losartan, or both"),
    (facts("James Lee"), "full name and date of birth"),
    (facts("Maria Santos", dict(drug="lisinopril")), "needs a clinician's approval"),
    (facts("Robert Hayes", dict(drug="atorvastatin")), "contact your pharmacy, Walgreens"),
    (facts("Carlos Mendez", dict(drug="montelukast")), "insurance might not cover"),
    (facts("Aisha Rahman", dict(drug="alprazolam")), "reviewing your request for alprazolam"),
    (facts("Tom Becker"), "Which medicine do you need?"),
])
def test_points_fit_the_result(known, expected):
    assert expected in points(known)


def test_each_medicine_gets_its_own_point():
    both = points(facts("Fatima Yusuf", dict(drug="losartan"), dict(drug="levothyroxine")))
    assert "losartan needs a clinician's approval" in both
    assert "reviewing your request for levothyroxine" in both


def test_no_record_details_when_the_patient_is_unclear():
    text = points(facts("James Lee", dict(used_for="diabetes")))
    assert "metformin" not in text and "CVS" not in text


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
    PretendClaude(""),
    PretendClaude(stop_reason="max_tokens"),
    PretendClaude(error=anthropic.APIConnectionError(request=httpx2.Request("POST", "https://example.test"))),
])
def test_unsafe_or_failed_drafts_use_standard_wording(client):
    result = draft(client, facts("Aisha Rahman", dict(drug="alprazolam")))
    assert result.written_by == "standard wording"
    assert result.problem
    assert result.reply == "Hi, thank you for your message. Our team is reviewing your request for alprazolam."


def test_all_standard_wording_passes_its_own_safety_check():
    for name, requests in [
        ("Tom Becker", [dict(used_for="blood pressure")]), ("James Lee", []), ("Maria Santos", [dict(drug="lisinopril")]),
        ("Carlos Mendez", [dict(drug="montelukast")]), ("Aisha Rahman", [dict(drug="alprazolam")]),
    ]:
        text = points(facts(name, *requests))
        assert unsafe(text, allowed=text) is None


def test_the_log_records_the_run_without_the_name(tmp_path):
    medicine = dict(drug="lisinopril", used_for=None, strength=None, says_out=False, wants_change=False, not_working=False)
    client = PretendClaude(form=Reading(medicines=[medicine], symptoms=[]))
    log = tmp_path / "logs" / "activity.jsonl"
    for _ in range(2):
        triage(client, RECORDS, "M01", "refill my lisinopril", "Maria Santos", log_file=log)
    lines = log.read_text().splitlines()
    entry = json.loads(lines[0])
    assert len(lines) == 2
    assert entry["result"] == "routine"
    assert entry["medicines"][0]["reasons"][0]["rule"] == "R1"
    assert entry["cost_dollars"] == pytest.approx(0.012)
    assert "Santos" not in lines[0]
