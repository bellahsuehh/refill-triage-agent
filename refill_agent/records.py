"""Loads the fake patients and answers simple questions about their records.

Pydantic checks that each record has the right shape, so a typo in the data
stops the program instead of causing a wrong answer.

A value of None means "missing from the record". The rules send those
patients to a clinician instead of guessing.
"""

from datetime import date
from pathlib import Path

from pydantic import BaseModel, Field

DATA_FILE = Path(__file__).parent.parent / "data" / "patients.json"


class Lab(BaseModel):
    name: str
    required_within_days: int = Field(gt=0)
    last_done: date | None = None

    def is_overdue(self, today: date) -> bool:
        if self.last_done is None or self.last_done > today:
            return True
        return (today - self.last_done).days > self.required_within_days


class Prescription(BaseModel):
    drug: str
    strength: str
    used_for: str
    controlled: bool | None = None
    schedule: str | None = None
    last_filled: date | None = None
    days_supplied: int | None = Field(default=None, gt=0)
    refills_left: int | None = Field(default=None, ge=0)
    expires: date | None = None
    lab: Lab | None = None

    def days_left(self, today: date) -> int | None:
        """Days of medicine the patient should still have. None if we can't tell."""
        if self.last_filled is None or self.days_supplied is None or self.last_filled > today:
            return None
        days_since_fill = (today - self.last_filled).days
        return max(0, self.days_supplied - days_since_fill)

    def has_valid_refills(self, today: date) -> bool | None:
        """True if the pharmacy can still fill it. None if we can't tell."""
        if self.refills_left is None or self.expires is None:
            return None
        return self.refills_left > 0 and self.expires >= today


class Patient(BaseModel):
    patient_id: str
    name: str
    date_of_birth: date
    last_appointment: date | None = None
    phone: str | None = None  # for staff only; the AI never sees it
    pharmacy: str
    prescriptions: list[Prescription]


class Records(BaseModel):
    today: date
    patients: list[Patient]

    def find_patients(self, name: str, date_of_birth: date | None) -> list[Patient]:
        """Every patient whose full name and birth date both match. No birth date, no match."""
        return [
            patient
            for patient in self.patients
            if patient.name.lower() == name.strip().lower()
            and patient.date_of_birth == date_of_birth
        ]


def load_records(path: Path = DATA_FILE) -> Records:
    return Records.model_validate_json(path.read_text())
