"""Runs one message through every step: investigate, double-check, decide, draft, log.

To try a practice message: uv run python -m refill_agent.triage M04
This uses your API key and costs a few cents.
"""

import csv
import json
import sys
import time
from datetime import date, datetime
from pathlib import Path

import anthropic
from pydantic import BaseModel

from refill_agent.agent import Investigation, investigate
from refill_agent.drafts import Draft, draft_reply
from refill_agent.reader import make_client
from refill_agent.records import Records, load_records
from refill_agent.rules import Decision, decide

PROJECT = Path(__file__).parent.parent
LOG_FILE = PROJECT / "logs" / "activity.jsonl"


class Triage(BaseModel):
    message_id: str
    investigation: Investigation
    decision: Decision
    draft: Draft
    seconds: float

    @property
    def cost(self) -> float:
        return self.investigation.cost + self.draft.cost


def triage(
    client: anthropic.Anthropic,
    records: Records,
    message_id: str,
    message: str,
    from_name: str,
    from_date_of_birth: date | None = None,
    log_file: Path = LOG_FILE,
) -> Triage:
    start = time.monotonic()
    investigation = investigate(client, records, message, from_name, from_date_of_birth)
    decision = decide(investigation.facts, records)
    draft = draft_reply(client, records, message, investigation.facts, decision)
    result = Triage(
        message_id=message_id,
        investigation=investigation,
        decision=decision,
        draft=draft,
        seconds=round(time.monotonic() - start, 1),
    )
    write_log(result, log_file)
    return result


def write_log(result: Triage, log_file: Path) -> None:
    """Add one line to the activity log. It leaves out the patient's name and the API key."""
    entry = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "message_id": result.message_id,
        "lookups": [lookup.model_dump() for lookup in result.investigation.lookups],
        "failed_checks": result.investigation.failed_checks,
        "emergency_words": result.investigation.emergency_words,
        "problem": result.investigation.problem,
        "result": result.decision.result,
        "high_priority": result.decision.high_priority,
        "message_reasons": [reason.model_dump() for reason in result.decision.message_reasons],
        "medicines": [medicine.model_dump() for medicine in result.decision.medicines],
        "draft": result.draft.model_dump(),
        "seconds": result.seconds,
        "cost_dollars": round(result.cost, 4),
    }
    log_file.parent.mkdir(exist_ok=True)
    with open(log_file, "a") as file:
        file.write(json.dumps(entry) + "\n")


def main() -> None:
    with open(PROJECT / "data" / "practice_messages.csv", newline="") as file:
        messages = {row["message_id"]: row for row in csv.DictReader(file)}
    if len(sys.argv) != 2 or sys.argv[1] not in messages:
        sys.exit("Choose one practice message, such as: uv run python -m refill_agent.triage M04")

    row = messages[sys.argv[1]]
    born = row["from_date_of_birth"]
    result = triage(
        make_client(), load_records(), row["message_id"], row["message"], row["from_name"],
        date.fromisoformat(born) if born else None,
    )
    print(f"Message:  {row['message']}")
    print(f"Lookups:  {', '.join(lookup.tool for lookup in result.investigation.lookups) or 'none'}")
    print(f"Result:   {result.decision.result}{' (high priority)' if result.decision.high_priority else ''}")
    for reason in result.decision.message_reasons:
        print(f"  - {reason.text} ({reason.rule})")
    for medicine in result.decision.medicines:
        why = "; ".join(f"{reason.text} ({reason.rule})" for reason in medicine.reasons)
        print(f"  - {medicine.medicine}: {medicine.result}. {why}")
    print(f"Staff:    {result.draft.staff_note}")
    for detail in result.draft.for_staff_only:
        print(f"Staff only: {detail}")
    if result.draft.reply:
        print(f"Draft ({result.draft.written_by}): {result.draft.reply}")
    print(f"{result.seconds} seconds, ${result.cost:.4f}")


if __name__ == "__main__":
    main()
