"""Lets Claude investigate one message by choosing its own lookups.

Each round, Claude either asks for lookups or fills in the form. After
MAX_LOOKUPS lookups without an answer, the message goes to a person.
Claude still never picks where the message goes: decide() in rules.py does.
"""

from datetime import date

import anthropic
from pydantic import BaseModel, ValidationError

from refill_agent.reader import (
    INSTRUCTIONS, MAX_OUTPUT_TOKENS, MODEL, Reading, ReadResult, cost_of, explain, fill_in_facts, send_to_a_person, wrap,
)
from refill_agent.records import Records
from refill_agent.rules import MessageFacts
from refill_agent.tools import TOOLS, Lookups

MAX_LOOKUPS = 6

AGENT_INSTRUCTIONS = f"""\
{INSTRUCTIONS}
You have lookups that show the sender's record. Use the ones you need to work out
which medicine the patient means, and skip the ones you don't. You have at most
{MAX_LOOKUPS} lookups, then you must fill in the form.

- If a lookup shows the patient's word and a medicine on their record are the same
  medicine, give the name on the record.
- If more than one medicine on the record fits, don't choose. Leave the name empty
  and say what it treats, in the record's words.
- If the medicine is not on the record, give the name the patient used.
- Give a strength only if the patient wrote one. Don't copy it from the record.
"""


class Lookup(BaseModel):
    """One lookup Claude chose, and what it found."""

    tool: str
    inputs: dict
    found: str


class Investigation(ReadResult):
    lookups: list[Lookup] = []


def investigate(
    client: anthropic.Anthropic,
    records: Records,
    message: str,
    from_name: str,
    from_date_of_birth: date | None = None,
) -> Investigation:
    # MessageFacts turns a birth date written as text into a real date, so the
    # lookups and the rules always search for the same patient.
    sender = MessageFacts(from_name=from_name, from_date_of_birth=from_date_of_birth)
    tools = Lookups(records, sender.from_name, sender.from_date_of_birth)
    conversation = [{"role": "user", "content": wrap(message)}]
    lookups: list[Lookup] = []
    cost = 0.0

    def finish(result: ReadResult) -> Investigation:
        return Investigation(**dict(result), lookups=lookups)

    def give_up(problem: str) -> Investigation:
        return finish(send_to_a_person(problem, from_name, from_date_of_birth, cost))

    while True:
        try:
            response = client.messages.parse(
                model=MODEL,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=AGENT_INSTRUCTIONS,
                messages=conversation,
                tools=TOOLS,
                output_format=Reading,
            )
        except (anthropic.APIError, ValidationError) as error:
            return give_up(explain(error))
        cost += cost_of(response)

        if response.stop_reason == "end_turn" and response.parsed_output is not None:
            return finish(fill_in_facts(response.parsed_output, from_name, from_date_of_birth, cost))

        requests = [block for block in response.content if block.type == "tool_use"]
        if response.stop_reason != "tool_use" or not requests:
            return give_up(f"Claude did not finish its answer ({response.stop_reason})")
        if len(lookups) + len(requests) > MAX_LOOKUPS:
            return give_up(f"Claude needed more than {MAX_LOOKUPS} lookups")

        answers = []
        for request in requests:
            try:
                found, failed = tools.run(request.name, request.input), False
            except (KeyError, TypeError, AttributeError):
                found, failed = "That lookup does not exist or was asked for in the wrong way", True
            lookups.append(Lookup(tool=request.name, inputs=request.input, found=found))
            answers.append({"type": "tool_result", "tool_use_id": request.id, "content": found, "is_error": failed})
        conversation += [{"role": "assistant", "content": response.content}, {"role": "user", "content": answers}]
