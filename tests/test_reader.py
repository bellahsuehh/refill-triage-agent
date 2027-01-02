"""Checks the message reader with pretend replies, so these tests are free.

They check what our code does with Claude's answer. They do not show how well
Claude reads, which needs real runs.
"""

from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from pydantic import ValidationError

from refill_agent import reader
from refill_agent.reader import Reading, read_message
from refill_agent.records import load_records
from refill_agent.rules import decide

MARIA_BORN = next(p.date_of_birth for p in load_records().patients if p.name == "Maria Santos")
REQUEST = httpx2.Request("POST", "https://example.test")
LISINOPRIL = dict(drug="lisinopril", used_for=None, strength=None, says_out=False, wants_change=False, not_working=False, stopped=None)


class PretendClaude:
    """Gives a prepared reply, or fails in a prepared way, and remembers what it was sent."""

    def __init__(self, reply=None, stop_reason="end_turn", error=None):
        self.reply, self.stop_reason, self.error = reply, stop_reason, error
        self.messages = self

    def parse(self, **sent):
        self.sent = sent
        if self.error:
            raise self.error
        return SimpleNamespace(
            stop_reason=self.stop_reason,
            parsed_output=self.reply,
            usage=SimpleNamespace(input_tokens=1000, output_tokens=100),
        )


def reading(symptoms=(), **medicine):
    return Reading(medicines=[LISINOPRIL | medicine], symptoms=list(symptoms))


def read(client):
    return read_message(client, "refill my lisinopril", "Maria Santos", MARIA_BORN)


def bad_form():
    try:
        Reading.model_validate({})
    except ValidationError as error:
        return error


def test_facts_reach_the_rules():
    result = read(PretendClaude(reading(says_out=True)))
    assert result.problem is None
    assert result.facts.requests[0].drug == "lisinopril"
    assert decide(result.facts, load_records()).rules == ["C6"]


@pytest.mark.parametrize("emergency, rule", [(True, "U1"), (False, "C1")])
def test_symptoms_reach_the_rules(emergency, rule):
    result = read(PretendClaude(reading(symptoms=[dict(quote="my words", emergency=emergency)])))
    assert decide(result.facts, load_records()).rules == [rule]


def test_cost_is_counted():
    assert read(PretendClaude(reading())).cost == pytest.approx(0.003)


def test_name_is_not_sent_to_claude():
    client = PretendClaude(reading())
    read(client)
    assert "refill my lisinopril" in str(client.sent)
    assert "Santos" not in str(client.sent)


@pytest.mark.parametrize("client", [
    PretendClaude(error=anthropic.APIConnectionError(request=REQUEST)),
    PretendClaude(error=anthropic.APITimeoutError(request=REQUEST)),
    PretendClaude(error=anthropic.AuthenticationError("bad key", response=httpx2.Response(401, request=REQUEST), body=None)),
    PretendClaude(error=anthropic.InternalServerError("down", response=httpx2.Response(500, request=REQUEST), body=None)),
    PretendClaude(error=bad_form()),
    PretendClaude(reading(), stop_reason="max_tokens"),
    PretendClaude(reading(), stop_reason="schema_enforcement_failed"),
    PretendClaude(None, stop_reason="refusal"),
    PretendClaude(None),
])
def test_any_failure_goes_to_a_person(client):
    result = read(client)
    assert result.problem
    decision = decide(result.facts, load_records())
    assert decision.result == "review"
    assert "C9" in decision.rules


def test_missing_key_gives_a_clear_message(tmp_path, monkeypatch):
    monkeypatch.setattr(reader, "ENV_FILE", tmp_path / ".env")
    with pytest.raises(RuntimeError, match="No API key"):
        reader.make_client()
