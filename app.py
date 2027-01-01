"""The review page. Start it with: uv run streamlit run app.py

It only reads saved results. It never calls the AI and never needs the API key,
so visitors can't spend money. Decisions made here disappear when the page is
closed, and nothing is sent to anyone.
"""

import html
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

import streamlit as st

from refill_agent.records import Patient, Prescription, load_records

PROJECT = Path(__file__).parent
SAVED = PROJECT / "examples" / "saved_runs.json"
PAST_REQUESTS = PROJECT / "data" / "past_requests.json"

# Most serious first: (name, color, what staff do)
RESULTS = {
    "urgent": ("Urgent", "#b3261e", "Call this patient now."),
    "review": ("Needs review", "#945200", "A clinician must look before anything happens."),
    "info": ("Needs more info", "#1f5a99", "Ask the patient a question first."),
    "routine": ("Routine renewal", "#226b40", "A clinician still approves it, but no in-depth review is needed."),
    "pharmacy": ("Pharmacy", "#4d5963", "Refills remain, so the pharmacy can handle it."),
}
LOOKUPS = {
    "find_patient": "Find patient",
    "see_prescriptions": "See prescriptions",
    "look_up_drug_name": "Look up drug name",
    "see_past_requests": "See past requests",
}

STYLE = """
.stApp {background: #f5f6f8;}
.stAppHeader {background: transparent;}
.stMainBlockContainer {max-width: 1200px; padding-top: 2rem; padding-bottom: 2rem;}
h1 {font-size: 1.6rem !important; font-weight: 600 !important; letter-spacing: -.01em; padding: 0 !important;}
h2 {font-size: 1.9rem !important; font-weight: 600 !important; letter-spacing: -.01em; padding: 0 !important;}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {color: #4b5563 !important; opacity: 1;}

/* The top */
.st-key-top {gap: .75rem;}
.demo {margin: .2rem 0 0; font-size: .875rem; color: #4b5563;}
.st-key-show [role="radiogroup"] {gap: .5rem;}
.st-key-show button {
    padding: .35rem .8rem; min-height: 0; border: 1px solid #cbd0d8 !important; border-radius: 6px !important;
    background: white !important; color: #1f2937 !important;
}
.st-key-show button p {font-size: .875rem; color: inherit !important;}
.st-key-show button[aria-checked="true"] {
    background: #1f2937 !important; border-color: #1f2937 !important; color: white !important;
}

/* The two white panels */
.st-key-messages, [class*="st-key-detail_"] {background: white; border: 1px solid #d3d7de; border-radius: 8px;}
.st-key-messages {padding: .25rem 0 1rem; gap: 0; overflow: hidden;}
.st-key-messages [data-testid="stCaptionContainer"] {padding: .75rem 1rem 0;}
[class*="st-key-detail_"] {padding: 1.5rem 1.75rem; gap: .9rem;}

/* The list */
.group {
    display: flex; align-items: center; gap: .5rem; margin: 0; padding: .9rem 1rem .45rem;
    font-size: .8rem; font-weight: 600; color: #1f2937;
}
.group::before {content: ""; width: .55rem; height: .55rem; border-radius: 50%; background: var(--tone);}
.group span {margin-left: auto; font-weight: 400; color: #4b5563;}
[class*="st-key-list_"] {gap: 0;}
[class*="st-key-open_"] button {
    justify-content: flex-start; text-align: left; border: 0; border-top: 1px solid #e5e7eb; border-radius: 0;
    background: white; padding: .55rem 1rem; min-height: 0;
}
[class*="st-key-open_"] button:hover {background: #f5f6f8;}
[class*="st-key-open_"] button[kind="primary"] {background: #eef0f4; box-shadow: inset 3px 0 0 var(--tone);}
[class*="st-key-open_"] button > div, [class*="st-key-open_"] button span {
    justify-content: flex-start; min-width: 0; max-width: 100%;
}
[class*="st-key-open_"] button p {
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: .85rem; line-height: 1.5; color: #4b5563;
}
[class*="st-key-open_"] button strong {font-size: .95rem; font-weight: 600; color: #111827;}
[class*="st-key-open_"] button p span {margin-left: .35rem; font-size: .75rem; color: #6b7280 !important;}
[class*="st-key-open_"] button p span::after {content: "\\A"; white-space: pre;}  /* the message starts a new line */

/* The chosen message */
.result {display: flex; flex-wrap: wrap; align-items: center; gap: .6rem; color: #111827;}
.result span {
    background: color-mix(in srgb, var(--tone) 11%, white); color: var(--tone); border-radius: 4px;
    padding: .15rem .55rem; font-size: .875rem; font-weight: 600;
}
.quote {
    margin: 0; padding: .8rem 1rem; border-left: 3px solid var(--tone); background: #f5f6f8;
    color: #111827; font-size: 1.1rem; line-height: 1.5;
}
.quote small, .label {display: block; margin: 0; font-size: .8rem; font-weight: 600; color: #4b5563;}
.record {border: 1px solid #d3d7de; border-radius: 8px; overflow-x: auto; color: #111827; font-size: .95rem;}
.record .facts {display: flex; flex-wrap: wrap; gap: .5rem 2.5rem; padding: .7rem 1rem; background: #f5f6f8;}
.record small {display: block; font-size: .8rem; color: #4b5563;}
.record .facts small, .record th {font-size: .8rem; font-weight: 700; color: #4b5563;}
.record table {width: 100%; border-collapse: collapse; margin: 0;}
.record th, .record td {text-align: left; vertical-align: top; padding: .5rem .6rem; border: 0; border-top: 1px solid #e5e7eb;}
.record th:first-child, .record td:first-child {padding-left: 1rem;}
.record th, .record td:not(:first-child) {white-space: nowrap;}
.record .past {padding: .6rem 1rem; border-top: 1px solid #e5e7eb;}
[class*="st-key-detail_"] textarea {background: white; border: 1px solid #9097a3; border-radius: 6px;}

/* On a computer, the chosen message stays in view while the list scrolls */
@media (min-width: 641px) {
    [data-testid="stColumn"]:has([class*="st-key-detail_"]) {
        position: sticky; top: 1rem; align-self: flex-start; max-height: calc(100vh - 2rem); overflow-y: auto;
    }
}
""" + "".join(
    f".st-key-list_{key}, .st-key-detail_{key} {{--tone: {color};}}" for key, (_, color, _) in RESULTS.items()
)


def load_runs() -> list[dict]:
    order = list(RESULTS)
    runs = json.loads(SAVED.read_text())
    return sorted(
        runs, key=lambda run: (order.index(run["decision"]["result"]), not is_high_priority(run), run["message_id"])
    )


def is_high_priority(run: dict) -> bool:
    return any(medicine["high_priority"] for medicine in run["decision"]["medicines"])


def birth_date(run: dict) -> str:
    """The birth date the patient gave in the message."""
    born = run["from_date_of_birth"]
    return day(date.fromisoformat(born)) if born else "No birth date"


def plain(text: str) -> str:
    """Keeps a patient's punctuation from being read as formatting."""
    return re.sub(r"([\\`*_\[\]:$~#<>])", r"\\\1", text)


def show_list(runs: list[dict], chosen: str) -> None:
    """One colored group for each result."""
    done = st.session_state.decisions
    for result, (name, _, _) in RESULTS.items():
        group = [run for run in runs if run["decision"]["result"] == result]
        if not group:
            continue
        with st.container(key=f"list_{result}"):
            st.html(f'<p class="group">{name}<span>{len(group)}</span></p>')
            for run in group:
                message_id = run["message_id"]
                mark = "✓ " if message_id in done else ""
                if st.button(
                    f"**{mark}{run['from_name']}** :gray[{birth_date(run)}] {plain(run['message'])}", key=f"open_{message_id}",
                    width="stretch", type="primary" if message_id == chosen else "secondary",
                ):
                    st.session_state.chosen = message_id
                    st.rerun()


def show_message(run: dict) -> None:
    decision, draft = run["decision"], run["draft"]
    name, _, action = RESULTS[decision["result"]]
    priority = " · High priority" if is_high_priority(run) else ""

    st.header(run["from_name"], anchor=False)
    st.caption(f"Born {birth_date(run)}" if run["from_date_of_birth"] else "No birth date given")
    st.html(f'<div class="result"><span>{name}{priority}</span>{action}</div>')
    st.html(f'<p class="quote"><small>Patient\'s message</small>{html.escape(run["message"])}</p>')

    label("Why")
    reasons = [f"{reason['text']} ({reason['rule']})" for reason in decision["message_reasons"]]
    for medicine in decision["medicines"]:
        why = "; ".join(f"{reason['text']} ({reason['rule']})" for reason in medicine["reasons"])
        if why:
            reasons.append(f"**{medicine['medicine'].capitalize()}:** {RESULTS[medicine['result']][0]}. {why}")
    st.markdown("\n".join(f"- {reason}" for reason in reasons))
    if draft["for_staff_only"]:
        label("For staff only, not in the reply")
        st.markdown("; ".join(draft["for_staff_only"]))

    show_record(run)
    show_decision(run["message_id"], decision["result"], draft)
    show_lookups(run)


def label(text: str) -> None:
    st.html(f'<p class="label">{text}</p>')


def show_record(run: dict) -> None:
    """The patient's record, only if the name and birth date match exactly one patient."""
    records = load_records()
    born = run["from_date_of_birth"]
    patients = records.find_patients(run["from_name"], date.fromisoformat(born) if born else None)
    label("Patient record")
    if len(patients) != 1:
        st.markdown("No record shown, because the name and date of birth don't match one patient.")
        return

    patient, today = patients[0], records.today
    rows = "".join(prescription_row(prescription, today) for prescription in patient.prescriptions)
    st.html(
        f"""<div class="record">
        <div class="facts">
            <div><small>Preferred pharmacy</small>{html.escape(patient.pharmacy)}</div>
            <div><small>Last appointment</small>{day(patient.last_appointment)}</div>
        </div>
        <table><tr><th>Medicine</th><th>Last filled</th><th>Days left</th><th>Refills left</th><th>Expires</th></tr>
        {rows}</table>
        <div class="past"><small><b>Past requests</b></small>{past_requests(patient)}</div>
        </div>"""
    )
    st.caption(f"Days left are counted from the demo's pretend date, {day(today)}.")


def prescription_row(prescription: Prescription, today: date) -> str:
    notes = [f"For {prescription.used_for}"]
    if prescription.controlled:
        notes.append(f"Controlled, Schedule {prescription.schedule}" if prescription.schedule else "Controlled")
    if prescription.lab:
        overdue = " (overdue)" if prescription.lab.is_overdue(today) else ""
        notes.append(f"{prescription.lab.name} test: {day(prescription.lab.last_done)}{overdue}")
    supply = f"<small>{prescription.days_supplied}-day supply</small>" if prescription.days_supplied else ""
    return (
        f"<tr><td><b>{html.escape(prescription.drug.capitalize())} {html.escape(prescription.strength)}</b>"
        + "".join(f"<small>{html.escape(note)}</small>" for note in notes)
        + f"</td><td>{day(prescription.last_filled)}{supply}</td><td>{known(prescription.days_left(today))}</td>"
        f"<td>{known(prescription.refills_left)}</td><td>{day(prescription.expires)}</td></tr>"
    )


def past_requests(patient: Patient) -> str:
    requests = [item for item in json.loads(PAST_REQUESTS.read_text()) if item["patient_id"] == patient.patient_id]
    if not requests:
        return "None on record"
    return "<br>".join(
        f"{day(date.fromisoformat(item['date']))}: "
        + html.escape(f"{item['drug'].capitalize()} {item['strength']}, sent to {item['pharmacy']}")
        for item in sorted(requests, key=lambda item: item["date"], reverse=True)
    )


def day(value: date | None) -> str:
    return f"{value:%b} {value.day}, {value.year}" if value else "Not on record"


def known(value: int | None) -> str:
    return "Not on record" if value is None else str(value)


def show_lookups(run: dict) -> None:
    investigation = run["investigation"]
    with st.expander("What the AI looked up"):
        if not investigation["lookups"]:
            st.write("Nothing. The AI didn't use any lookups for this message.")
        for lookup in investigation["lookups"]:
            asked = ", ".join(str(value) for value in lookup["inputs"].values())
            st.markdown(f"**{LOOKUPS.get(lookup['tool'], lookup['tool'])}**{f': {asked}' if asked else ''}")
            st.json(lookup["found"], expanded=False)
        for check in investigation["failed_checks"]:
            st.write(f"The double-check asked the AI to try again: {check}")
        st.caption(f"{run['seconds']} seconds, ${run['cost']:.3f}")


def show_decision(message_id: str, result: str, draft: dict) -> None:
    done = st.session_state.decisions
    if message_id in done:
        st.success(f"You chose: {done[message_id]}")
        if st.button("Undo", key=f"undo_{message_id}"):
            del done[message_id]
            st.rerun()
        return

    if result == "urgent" or not draft["reply"]:
        st.caption("No reply was drafted." if result == "urgent" else draft["staff_note"])
        choices = ["I called this patient", "Send to a clinician"]
        ready = True
    else:
        st.text_area("Draft reply (edit before using)", draft["reply"], key=f"draft_{message_id}", height=110)
        ready = st.checkbox("I verified who this patient is", key=f"verified_{message_id}")
        choices = ["Accept", "Send to a clinician", "Send to the pharmacy"]
    with st.container(horizontal=True):
        for choice in choices:
            needs_check = choice != "Send to a clinician" and not ready
            if choice == "Send to the pharmacy" and result != "pharmacy":
                needs_check = True  # the rules only allow this when refills remain
            if st.button(
                choice, key=f"{choice}_{message_id}", disabled=needs_check,
                type="primary" if choice == choices[0] else "secondary",
            ):
                done[message_id] = choice
                st.rerun()
    if not ready:
        st.caption("Verify the patient first.")
    if result not in ("urgent", "pharmacy"):
        st.caption("Send to the pharmacy is off because our rules don't send this message straight there.")


def main() -> None:
    st.set_page_config(page_title="Refill triage review", page_icon="💊", layout="wide")
    st.html(f"<style>{STYLE}</style>")
    runs = load_runs()
    st.session_state.setdefault("decisions", {})
    st.session_state.setdefault("chosen", runs[0]["message_id"])

    counts = Counter(run["decision"]["result"] for run in runs)
    with st.container(key="top"):
        st.title("Refill triage review", anchor=False)
        st.html(
            '<p class="demo">Demo with made-up patients and saved results. Nothing is sent or approved. Not for medical use.</p>'
        )
        picked = st.pills(
            "Show", ["all", *RESULTS], default="all", key="show", label_visibility="collapsed",
            format_func=lambda key: f"All {len(runs)}" if key == "all" else f"{RESULTS[key][0]} {counts[key]}",
        )
    visible = [run for run in runs if picked in (None, "all", run["decision"]["result"])]
    shown = next((run for run in visible if run["message_id"] == st.session_state.chosen), visible[0])

    left, right = st.columns([2, 3], gap="medium")
    with left, st.container(key="messages"):
        show_list(visible, shown["message_id"])
        st.caption(f"{len(st.session_state.decisions)} of {len(runs)} handled")
    with right, st.container(key=f"detail_{shown['decision']['result']}"):
        show_message(shown)


if __name__ == "__main__":
    main()
