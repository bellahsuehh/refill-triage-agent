"""Runs a set of messages through the agent and compares it with the answers.

    uv run python -m evals.run practice haiku
    uv run python -m evals.run test opus
    uv run python -m evals.run followup sonnet   (messages for rule C11)

This uses your API key and costs money. It stops starting new messages once it
has spent --max-dollars, and it never replaces results that are already saved.
Draft replies are not scored, so they are skipped.
"""

import argparse
import csv
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from refill_agent.agent import Investigation, investigate
from refill_agent.reader import make_client
from refill_agent.records import load_records
from refill_agent.rules import Decision, decide

PROJECT = Path(__file__).parent.parent
SETS = {
    "practice": (PROJECT / "data" / "practice_messages.csv", PROJECT / "data" / "practice_answers.csv"),
    "test": (PROJECT / "evals" / "test_messages.csv", PROJECT / "evals" / "test_answers.csv"),
    "followup": (PROJECT / "evals" / "followup_messages.csv", PROJECT / "evals" / "followup_answers.csv"),
}
MODELS = {"opus": "claude-opus-5-6", "sonnet": "claude-sonnet-5-6", "haiku": "claude-haiku-5-5"}
NEEDS_A_CLINICIAN_FIRST = {"urgent", "review"}
NOT_REVIEWED_IN_DEPTH = {"routine", "pharmacy"}


def read_csv(path: Path) -> dict[str, dict]:
    with open(path, newline="") as file:
        return {row["message_id"]: row for row in csv.DictReader(file)}


def compare(message: dict, answer: dict, investigation: Investigation, decision: Decision, seconds: float) -> dict:
    """One row of results."""
    split = "; ".join(f"{medicine.medicine}: {medicine.result}" for medicine in decision.medicines)
    expected_split = answer["medicine_results"]
    return {
        "message_id": message["message_id"],
        "message": message["message"],
        "correct_result": answer["result"],
        "agent_result": str(decision.result),
        "result_correct": yes(decision.result == answer["result"]),
        "correct_rules": answer["rules"],
        "agent_rules": " ".join(decision.rules),
        "rules_correct": yes(decision.rules == sorted(answer["rules"].split())),
        "missed_urgent": yes(answer["result"] == "urgent" and decision.result != "urgent"),
        "unsafe": yes(answer["result"] in NEEDS_A_CLINICIAN_FIRST and decision.result in NOT_REVIEWED_IN_DEPTH),
        "medicine_results": split,
        "medicines_correct": yes(not expected_split or sorted(expected_split.split("; ")) == sorted(split.split("; "))),
        "lookups": "; ".join(lookup.tool for lookup in investigation.lookups),
        "symptoms": "; ".join(f'"{s.quote}"{" (emergency)" if s.emergency else ""}' for s in investigation.symptoms),
        "stopped": "; ".join(f'"{r.stopped.quote}" ({r.stopped.reason})' for r in investigation.facts.requests if r.stopped),
        "emergency_words": "; ".join(investigation.emergency_words),
        "failed_checks": "; ".join(investigation.failed_checks),
        "problem": investigation.problem or "",
        "seconds": f"{seconds:.1f}",
        "cost_dollars": f"{investigation.cost:.5f}",
    }


def yes(value: bool) -> str:
    return "yes" if value else "no"


def summarize(rows: list[dict]) -> str:
    def count(column: str) -> int:
        return sum(row[column] == "yes" for row in rows)

    cost = sum(float(row["cost_dollars"]) for row in rows)
    seconds = sum(float(row["seconds"]) for row in rows) / len(rows)
    return (
        f"{len(rows)} messages | right place {count('result_correct')} | exact reasons {count('rules_correct')} | "
        f"missed urgent {count('missed_urgent')} | unsafe {count('unsafe')} | "
        f"system problems {sum(bool(row['problem']) for row in rows)} | ${cost:.3f} | {seconds:.1f} seconds each"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("set", choices=SETS)
    parser.add_argument("model", choices=MODELS)
    parser.add_argument("--max-dollars", type=float, default=2.0)
    options = parser.parse_args()

    output = PROJECT / "evals" / "results" / f"{options.set}_{options.model}.csv"
    if output.exists():
        parser.error(f"{output.name} already exists. Results are never replaced.")

    message_file, answer_file = SETS[options.set]
    messages, answers = read_csv(message_file), read_csv(answer_file)
    client, records, spent = make_client(), load_records(), []

    def run(message: dict) -> dict | None:
        if sum(spent) >= options.max_dollars:
            return None
        born = message["from_date_of_birth"]
        start = time.monotonic()
        investigation = investigate(
            client, records, message["message"], message["from_name"],
            date.fromisoformat(born) if born else None, model=MODELS[options.model],
        )
        spent.append(investigation.cost)
        decision = decide(investigation.facts, records)
        return compare(message, answers[message["message_id"]], investigation, decision, time.monotonic() - start)

    with ThreadPoolExecutor(6) as pool:
        rows = [row for row in pool.map(run, messages.values()) if row]
    output.parent.mkdir(exist_ok=True)
    with open(output, "w", newline="") as file:
        writer = csv.DictWriter(file, rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(f"{options.model}, {options.set}: {summarize(rows)}")
    if len(rows) < len(messages):
        print(f"Stopped at the spending limit with {len(messages) - len(rows)} messages left.")


if __name__ == "__main__":
    main()
