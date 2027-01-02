"""Runs a few made-up messages for real and saves the results for the review page.

    uv run python -m examples.make_examples        all of them, about 15 cents
    uv run python -m examples.make_examples T076   redo only these, about 1 cent each

This uses your API key. The review page only reads the
saved file, so visitors never use the key.
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from evals.run import PROJECT, SETS, read_csv
from refill_agent.reader import make_client
from refill_agent.records import load_records
from refill_agent.triage import triage

CHOSEN = [
    "T001", "T002", "T003", "T017", "T018", "T035", "T054", "T070",
    "T076", "T085", "T086", "T089", "T090", "T092", "T097", "T080", "S03",
]
SAVED = PROJECT / "examples" / "saved_runs.json"


def main() -> None:
    client, records = make_client(), load_records()
    messages = read_csv(SETS["test"][0]) | read_csv(SETS["followup"][0])

    def run(message_id: str) -> dict:
        row = messages[message_id]
        born = date.fromisoformat(row["from_date_of_birth"]) if row["from_date_of_birth"] else None
        result = triage(client, records, message_id, row["message"], row["from_name"], born)
        return {
            "from_name": row["from_name"],
            "from_date_of_birth": row["from_date_of_birth"],
            "message": row["message"],
            "cost": round(result.cost, 4),
        } | result.model_dump(mode="json")

    with ThreadPoolExecutor(4) as pool:
        runs = list(pool.map(run, sys.argv[1:] or CHOSEN))
    saved = json.loads(SAVED.read_text()) if SAVED.exists() else []
    everything = {entry["message_id"]: entry for entry in saved + runs}
    SAVED.write_text(json.dumps([everything[message_id] for message_id in CHOSEN], indent=2) + "\n")
    print(f"Saved {len(runs)} runs for ${sum(run['cost'] for run in runs):.3f}")


if __name__ == "__main__":
    main()
