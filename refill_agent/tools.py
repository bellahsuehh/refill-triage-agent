"""The lookups Claude can choose from. They can only look, never change anything.

Code works out whose record to open from the sender's details. Claude can't pick
the patient, so nothing in a message can make it open someone else's record.
"""

import json
from datetime import date
from pathlib import Path

from refill_agent.records import Records

DATA = Path(__file__).parent.parent / "data"


def describe(name: str, description: str, /, **inputs: str) -> dict:
    """Describe one lookup in the format Claude expects."""
    return {
        "name": name,
        "description": description,
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {key: {"type": "string", "description": text} for key, text in inputs.items()},
            "required": list(inputs),
            "additionalProperties": False,
        },
    }


TOOLS = [
    describe("find_patient", "Check whether the sender's details match exactly one patient record."),
    describe("see_prescriptions", "List the sender's active prescriptions: name, strength and what each one treats."),
    describe(
        "look_up_drug_name",
        "Find a medicine's brand name, generic name and use. Helpful when a name is not on the sender's record.",
        name="A brand or generic name, such as 'Lipitor'",
    ),
    describe(
        "see_past_requests",
        "List the sender's earlier refill requests. Helpful for messages like 'same as last time'.",
    ),
]


class Lookups:
    """Runs the lookups for the sender of one message."""

    def __init__(self, records: Records, from_name: str, from_date_of_birth: date | None):
        self.matches = records.find_patients(from_name, from_date_of_birth)
        self.tools = {
            "find_patient": self.find_patient,
            "see_prescriptions": self.see_prescriptions,
            "look_up_drug_name": self.look_up_drug_name,
            "see_past_requests": self.see_past_requests,
        }

    def run(self, name: str, inputs: dict) -> str:
        """Run one lookup and return the answer as text. Raises an error if Claude asks for it wrongly."""
        return json.dumps(self.tools[name](**inputs))

    def find_patient(self) -> dict:
        return {"patients_matched": len(self.matches)}

    def see_prescriptions(self) -> list[dict] | dict:
        if len(self.matches) != 1:
            return self.no_single_match()
        return [
            {"drug": item.drug, "strength": item.strength, "used_for": item.used_for}
            for item in self.matches[0].prescriptions
        ]

    def see_past_requests(self) -> list[dict] | dict:
        if len(self.matches) != 1:
            return self.no_single_match()
        return [
            {key: value for key, value in request.items() if key != "patient_id"}
            for request in json.loads((DATA / "past_requests.json").read_text())
            if request["patient_id"] == self.matches[0].patient_id
        ]

    def look_up_drug_name(self, name: str) -> dict:
        wanted = name.strip().lower()
        for drug in json.loads((DATA / "drug_names.json").read_text()):
            if wanted in (drug["brand"].lower(), drug["generic"].lower()):
                return drug
        return {"problem": "Not in our list of drug names"}

    def no_single_match(self) -> dict:
        return {"problem": f"{len(self.matches)} patients match the sender's full name and birth date, so no record can be opened"}
