"""Checks the lookups and the agent's limits with pretend replies, so these tests are free."""

import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from refill_agent.agent import MAX_COST, MAX_LOOKUPS, investigate
from refill_agent.reader import Reading
from refill_agent.records import load_records
from refill_agent.rules import decide
from refill_agent.tools import TOOLS, Lookups

RECORDS = load_records()
DATA = Path(__file__).parent.parent / "data"


def asks_for(*names, **inputs):
    """A pretend reply where Claude asks for these lookups."""
    blocks = [SimpleNamespace(type="tool_use", id=f"id{i}", name=name, input=inputs) for i, name in enumerate(names)]
    return reply("tool_use", blocks)


def answers(drug, symptoms=()):
    """A pretend reply where Claude fills in the form."""
    medicine = dict(drug=drug, used_for=None, strength=None, says_out=False, wants_change=False, not_working=False, stopped=None)
    return reply("end_turn", [], Reading(medicines=[medicine], symptoms=list(symptoms)))


def reply(stop_reason, blocks, form=None):
    usage = SimpleNamespace(input_tokens=1000, output_tokens=100)
    return SimpleNamespace(stop_reason=stop_reason, content=blocks, parsed_output=form, usage=usage)


class PretendClaude:
    """Gives the prepared replies in order, and remembers what it was sent."""

    def __init__(self, *replies):
        self.replies, self.sent, self.messages = list(replies), [], self

    def parse(self, **sent):
        self.sent.append(sent | {"messages": list(sent["messages"])})
        answer = self.replies.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def run(*replies, born=date(1985, 12, 2), message="refill xanax pls", name="Aisha Rahman"):
    client = PretendClaude(*replies)
    return investigate(client, RECORDS, message, name, born), client


def test_lookup_answers_go_back_to_claude_and_are_recorded():
    result, client = run(asks_for("look_up_drug_name", name="xanax"), asks_for("see_prescriptions"), answers("alprazolam"))
    assert [lookup.tool for lookup in result.lookups] == ["look_up_drug_name", "see_prescriptions"]
    assert "alprazolam" in client.sent[1]["messages"][-1]["content"][0]["content"]
    assert client.sent[1]["messages"][-1]["content"][0]["tool_use_id"] == "id0"
    assert result.cost == pytest.approx(3 * 0.003)
    assert decide(result.facts, RECORDS).rules == ["C2"]


@pytest.mark.parametrize("born", ["1985-12-02", date(1985, 12, 2)])
def test_birth_date_as_text_or_date_finds_the_patient(born):
    result, _ = run(asks_for("find_patient"), answers("xanax"), born=born)
    assert json.loads(result.lookups[0].found) == {"patients_matched": 1}


def test_six_lookups_are_allowed():
    result, _ = run(*[asks_for("see_prescriptions")] * MAX_LOOKUPS, answers("alprazolam"))
    assert MAX_LOOKUPS == 6
    assert result.problem is None
    assert len(result.lookups) == 6


@pytest.mark.parametrize("replies", [
    [asks_for("see_prescriptions")] * 7,
    [asks_for(*["see_prescriptions"] * 7)],
    [asks_for(*["see_prescriptions"] * 4), asks_for(*["see_prescriptions"] * 3)],
])
def test_a_seventh_lookup_goes_to_a_person(replies):
    result, _ = run(*replies)
    assert len(result.lookups) <= 6
    assert "more than 6" in result.problem
    assert "C9" in decide(result.facts, RECORDS).rules


@pytest.mark.parametrize("bad", [asks_for("delete_patient"), asks_for("find_patient", name="Maria Santos"), asks_for("look_up_drug_name")])
def test_a_wrong_lookup_gets_an_error_not_a_crash(bad):
    result, client = run(bad, answers("xanax"))
    assert client.sent[1]["messages"][-1]["content"][0]["is_error"]
    assert len(result.lookups) == 1


@pytest.mark.parametrize("failure", [
    anthropic.APIConnectionError(request=httpx2.Request("POST", "https://example.test")),
    reply("max_tokens", []),
    reply("refusal", []),
    reply("tool_use", []),
])
def test_a_failure_halfway_goes_to_a_person(failure):
    result, _ = run(asks_for("see_prescriptions"), failure)
    assert result.problem
    assert result.cost >= 0.003
    assert decide(result.facts, RECORDS).result == "review"


def expensive(answer):
    """The same pretend reply, but long enough to use up the whole cost limit."""
    answer.usage = SimpleNamespace(input_tokens=int(MAX_COST / 2 * 1_000_000), output_tokens=0)
    return answer


def test_the_cost_limit_sends_the_message_to_a_person():
    result, client = run(expensive(asks_for("see_prescriptions")), answers("alprazolam"))
    assert len(client.sent) == 1  # it stopped before paying for another answer
    assert result.problem == "This message reached its cost limit"
    assert decide(result.facts, RECORDS).result == "review"


def test_an_emergency_is_urgent_even_at_the_cost_limit():
    result, _ = run(expensive(asks_for("see_prescriptions")), message="refill xanax, my chest hurts")
    assert decide(result.facts, RECORDS).result == "urgent"


def test_a_finished_answer_is_kept_even_if_it_was_expensive():
    result, _ = run(expensive(answers("xanax")))
    assert result.problem is None


def test_name_is_not_sent_to_claude():
    _, client = run(asks_for("find_patient", "see_prescriptions", "see_past_requests"), answers("alprazolam"))
    assert "Aisha" not in str(client.sent) and "Rahman" not in str(client.sent)


# --- The double-check, its one retry, and emergencies ---


def test_a_made_up_medicine_gets_one_retry():
    result, client = run(answers("warfarin"), asks_for("see_prescriptions"), answers("alprazolam"))
    assert "warfarin" in client.sent[1]["messages"][-1]["content"]
    assert result.problem is None
    assert len(result.failed_checks) == 1
    assert decide(result.facts, RECORDS).rules == ["C2"]


def test_two_wrong_answers_go_to_a_person():
    result, client = run(answers("warfarin"), answers("warfarin"), answers("xanax"))
    assert len(client.sent) == 2
    assert "after one retry" in result.problem
    assert "C9" in decide(result.facts, RECORDS).rules


def test_an_emergency_claude_missed_is_still_urgent():
    result, _ = run(answers("xanax"), message="refill xanax, my chest hurts")
    assert result.emergency_words == ["chest"]
    assert decide(result.facts, RECORDS).result == "urgent"


def test_an_emergency_is_urgent_even_if_claude_is_down():
    down = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://example.test"))
    result, _ = run(down, message="cant breathe, need my xanax")
    assert result.problem
    assert decide(result.facts, RECORDS).result == "urgent"


def test_an_emergency_claude_saw_still_counts_if_its_quote_fails_the_check():
    wrong_quote = answers("xanax", symptoms=[dict(quote="not their words", emergency=True)])
    result, _ = run(wrong_quote, wrong_quote)
    assert result.problem
    assert decide(result.facts, RECORDS).result == "urgent"


# --- The lookups themselves ---


def look(tool, sender="Aisha Rahman", born=date(1985, 12, 2), **inputs):
    return json.loads(Lookups(RECORDS, sender, born).run(tool, inputs))


def test_lookups_show_only_the_sender():
    assert look("find_patient") == {"patients_matched": 1}
    assert [item["drug"] for item in look("see_prescriptions")] == ["alprazolam"]
    assert [item["drug"] for item in look("see_past_requests")] == ["alprazolam"]


@pytest.mark.parametrize("sender, born", [
    ("Aisha Rahman", None), ("Aisha Rahman", date(1985, 12, 3)), ("Sam Rivera", date(1985, 12, 2)),
])
@pytest.mark.parametrize("tool", ["see_prescriptions", "see_past_requests"])
def test_no_record_opens_unless_name_and_birth_date_match(tool, sender, born):
    assert look(tool, sender=sender, born=born)["problem"].startswith("0 patients")


def test_no_record_opens_if_two_patients_share_a_name_and_birth_date():
    aisha = next(p for p in RECORDS.patients if p.name == "Aisha Rahman")
    twins = RECORDS.model_copy(update={"patients": [aisha, aisha]})
    found = json.loads(Lookups(twins, aisha.name, aisha.date_of_birth).run("see_prescriptions", {}))
    assert found["problem"].startswith("2 patients")


@pytest.mark.parametrize("name", ["Xanax", "xanax ", "ALPRAZOLAM"])
def test_drug_names_are_found(name):
    assert look("look_up_drug_name", name=name)["generic"] == "alprazolam"


def test_unknown_drug_name_says_so():
    assert "problem" in look("look_up_drug_name", name="madeupinol")


def test_every_described_lookup_exists():
    assert {tool["name"] for tool in TOOLS} == set(Lookups(RECORDS, "Aisha Rahman", None).tools)


def test_fake_lookup_data_matches_the_patients():
    known = {(p.patient_id, rx.drug, rx.strength) for p in RECORDS.patients for rx in p.prescriptions}
    past = json.loads((DATA / "past_requests.json").read_text())
    assert {(r["patient_id"], r["drug"], r["strength"]) for r in past} <= known
    generics = {drug["generic"] for drug in json.loads((DATA / "drug_names.json").read_text())}
    assert {drug for _, drug, _ in known} <= generics
