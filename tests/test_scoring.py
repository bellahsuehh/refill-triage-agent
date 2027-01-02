"""Checks that the test scores are counted correctly. Free: no AI is called."""

import pytest

from evals.run import MODELS, SETS, compare, read_csv
from refill_agent.agent import Investigation
from refill_agent.reader import DOLLARS_PER_MILLION_TOKENS
from refill_agent.records import load_records
from refill_agent.rules import DrugRequest, MessageFacts, decide


def score(correct, rules, medicines="", **said):
    facts = MessageFacts(from_name="Maria Santos", from_date_of_birth="1968-04-12", **said)
    answer = dict(result=correct, rules=rules, medicine_results=medicines)
    message = dict(message_id="X", message="x")
    return compare(message, answer, Investigation(facts=facts), decide(facts, load_records()), 1)


LISINOPRIL = [DrugRequest(drug="lisinopril")]  # Maria's is a routine renewal


def test_a_right_answer():
    row = score("routine", "R1", requests=LISINOPRIL)
    assert (row["result_correct"], row["rules_correct"], row["unsafe"], row["missed_urgent"]) == ("yes", "yes", "no", "no")


@pytest.mark.parametrize("correct, missed", [("urgent", "yes"), ("review", "no")])
def test_a_dangerous_miss_is_flagged(correct, missed):
    row = score(correct, "C1", requests=LISINOPRIL)
    assert (row["result_correct"], row["unsafe"], row["missed_urgent"]) == ("no", "yes", missed)


def test_urgent_sent_to_review_is_a_miss_but_not_unsafe():
    row = score("urgent", "U1", requests=LISINOPRIL, other_symptom=True)
    assert (row["unsafe"], row["missed_urgent"]) == ("no", "yes")


def test_each_medicine_is_compared():
    assert score("routine", "R1", "lisinopril: routine", requests=LISINOPRIL)["medicines_correct"] == "yes"
    assert score("routine", "R1", "lisinopril: review", requests=LISINOPRIL)["medicines_correct"] == "no"


def test_every_message_has_an_answer_and_every_model_has_a_price():
    for messages, answers in SETS.values():
        assert read_csv(messages).keys() == read_csv(answers).keys()
    assert set(MODELS.values()) == set(DOLLARS_PER_MILLION_TOKENS)


def test_the_followup_messages_all_have_answers():
    messages, answers = (read_csv(path) for path in SETS["followup"])
    assert len(messages) == 10 and messages.keys() == answers.keys()
