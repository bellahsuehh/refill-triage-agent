"""The review page. Start it with: uv run streamlit run app.py

It only reads saved results. It never calls the AI and never needs the API key,
so visitors can't spend money. Decisions made here disappear when the page is
closed, and nothing is sent to anyone.
"""

import base64
import csv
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
    "urgent": ("Urgent", "#a33b2e", "Call this patient now."),
    "review": ("Needs review", "#85560a", "A clinician must look before anything happens."),
    "info": ("Needs more info", "#2f6690", "Ask the patient a question first."),
    "routine": ("Routine renewal", "#3f6b3a", "A clinician still approves it, but no in-depth review is needed."),
    "pharmacy": ("Pharmacy", "#5f5b55", "Refills remain, so the pharmacy can handle it."),
}
WHY = {
    "urgent": "Why this is urgent",
    "review": "Why this needs review",
    "info": "Why this needs more info",
    "routine": "Why this is a routine renewal",
    "pharmacy": "Why the pharmacy can handle this",
}
# What staff do for each result, from docs/RULES.md: (action, details). The first one is the suggested button.
NEXT_STEPS = {
    "urgent": [("Call the patient", "This could be an emergency.")],
    "review": [
        ("Send to clinician", "They must look before anything happens."),
        ("Reply to patient", "Use the reply box under their message."),
    ],
    "info": [("Gather more info", "Ask the question in the reply box under their message.")],
    "routine": [
        ("Send to clinician", "They still approve it, but no in-depth review is needed."),
        ("Reply to patient", "Use the reply box under their message."),
    ],
    "pharmacy": [
        ("Send to pharmacy", "Refills remain. Verify who the patient is first."),
        ("Reply to patient", "Use the reply box under their message to let them know."),
    ],
}
# What comes first for a symptom or a stopped medicine, from docs/RULES.md. The first one that fits leads the list.
TRIAGE_CALL = ("Call the patient to triage", "Ask about their symptoms before anyone decides on the refill.")
STOPPED_STEPS = {
    "symptoms": TRIAGE_CALL,
    "unclear": ("Ask why they stopped", "A nurse finds out the reason. Symptoms mean a clinician should look."),
    "choice": ("Check if it's okay to restart", "They forgot or chose to stop, so a nurse can look first."),
}
HOW_IT_WORKS = [  # (step, who does it, what happens)
    ("Investigate.", "AI", "Reads the message and chooses what to look up, such as the patient's prescriptions."),
    ("Double-check.", "Code", "Checks the AI's facts and searches the message for emergency words."),
    ("Decide.", "Code", "Applies the written rules and picks the group."),
    ("Draft.", "AI", "Writes a reply for staff to edit. Urgent messages get no draft."),
    ("Approve.", "Person", "Staff verify the patient and make the final decision."),
]
DIAGRAM_IN_WORDS = (
    "A patient's message goes to the AI, which looks things up in the records, up to 6 times. "
    "Code double-checks the answer. If it finds a problem, the AI tries again one time. "
    "If the answer is still wrong, the message goes to a clinician. Otherwise code decides the group "
    "using the written rules, the AI drafts a reply unless it is urgent, and a person verifies and approves."
)
RANKING = {
    "urgent": "It could be an emergency, so staff see it first.",
    "review": "Something needs a clinician's judgment, such as a symptom or a controlled drug.",
    "info": "We can't tell who it is, which medicine or which dose.",
    "routine": "It needs a renewal and every check passed.",
    "pharmacy": "Refills remain, so the clinic has nothing to renew.",
}
MODELS_TESTED = {"opus": "Opus 5.6", "sonnet": "Sonnet 5.6", "haiku": "Haiku 5.5"}
GITHUB = "https://github.com/bellahsuehh/refill-triage-agent"
LOOKUPS = {
    "find_patient": "Find patient",
    "see_prescriptions": "See prescriptions",
    "look_up_drug_name": "Look up drug name",
    "see_past_requests": "See past requests",
}

STYLE = """
.stApp {background: #f8f3f6;}
.stAppHeader {background: transparent;}
.stMainBlockContainer {max-width: 1200px; padding-top: 1.75rem; padding-bottom: 2rem;}
h1 {font-size: 1.6rem !important; font-weight: 600 !important; letter-spacing: -.01em; padding: 0 !important;}
h2 {font-size: 1.9rem !important; font-weight: 600 !important; letter-spacing: -.01em; padding: 0 !important;}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {color: #5b5159 !important; opacity: 1;}

/* The top */
.st-key-title {gap: 1.1rem; padding-bottom: .8rem; border-bottom: 2px solid #6b3f5e;}
.st-key-title h1 {color: #6b3f5e;}
.demo {margin: 0; font-size: .875rem; color: #5b5159;}
.st-key-show [role="radiogroup"] {gap: .5rem;}
.st-key-show button {
    padding: .35rem .8rem; min-height: 0; border: 1px solid #d3c1cc !important; border-radius: 6px !important;
    background: white !important; color: #2a2228 !important;
}
.st-key-show button p {font-size: .875rem; color: inherit !important;}
.st-key-show button[aria-checked="true"] {
    background: #6b3f5e !important; border-color: #6b3f5e !important; color: white !important;
}

/* The two white panels */
.st-key-messages, [class*="st-key-detail_"] {background: #ffffff; border: 1px solid #ddcfd8; border-radius: 8px;}
.st-key-messages {padding: 0 0 1rem; gap: 0; overflow: hidden;}
.st-key-messages [data-testid="stCaptionContainer"] {padding: .75rem 1rem 0;}
[class*="st-key-detail_"] {padding: 1.5rem 1.75rem; gap: .9rem;}

/* The list */
.group {
    display: flex; align-items: center; justify-content: space-between; margin: 0; padding: .6rem 1rem;
    border-left: 5px solid var(--tone); background: color-mix(in srgb, var(--tone) 14%, white);
    color: var(--tone); font-size: 1.1rem; font-weight: 700;
}
.group span {
    min-width: 1.6rem; padding: .1rem .45rem; border-radius: 1rem; background: var(--tone); color: white;
    font-size: .8rem; text-align: center;
}
[class*="st-key-list_"] {gap: 0;}
[class*="st-key-open_"] button {
    justify-content: flex-start; text-align: left; border: 0; border-top: 1px solid #ece2e8; border-radius: 0;
    background: #ffffff; padding: .55rem 1rem; min-height: 0;
}
[class*="st-key-open_"] button:hover {background: #f8f3f6;}
[class*="st-key-open_"] button[kind="primary"] {background: #f5edf2; box-shadow: inset 3px 0 0 var(--tone);}
[class*="st-key-open_"] button > div, [class*="st-key-open_"] button span {
    justify-content: flex-start; min-width: 0; max-width: 100%;
}
[class*="st-key-open_"] button > div, [class*="st-key-open_"] button > div > span,
[class*="st-key-open_"] button [data-testid="stMarkdownContainer"],
[class*="st-key-open_"] button p {width: 100%;}
[class*="st-key-open_"] button p {
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: .85rem; line-height: 1.5; color: #5b5159;
}
[class*="st-key-open_"] button strong {font-size: .95rem; font-weight: 600; color: #2a2228;}
[class*="st-key-open_"] button p span {float: right; font-size: .8rem; color: #5b5159 !important;}
[class*="st-key-open_"] button p em {font-style: normal; font-size: .8rem;}
[class*="st-key-open_"] button p em::before, [class*="st-key-open_"] button p em::after {
    content: "\\A"; white-space: pre;  /* puts the birth date on its own line */
}

/* The chosen message */
.result {display: flex; flex-wrap: wrap; align-items: center; gap: .6rem; color: #2a2228;}
.result span {
    background: color-mix(in srgb, var(--tone) 11%, white); color: var(--tone); border-radius: 4px;
    padding: .15rem .55rem; font-size: .875rem; font-weight: 600;
}
.chat {display: flex; align-items: flex-end; gap: .6rem; margin: .25rem 0;}
.chat .initials {
    flex: none; display: grid; place-items: center; width: 2.4rem; height: 2.4rem; border-radius: 50%;
    background: var(--tone); color: white; font-size: .85rem; font-weight: 600;
}
.chat .bubble {
    max-width: 85%; padding: .75rem 1.1rem; border-radius: 1.25rem 1.25rem 1.25rem .25rem;
    background: color-mix(in srgb, var(--tone) 12%, white); color: #2a2228; font-size: 1.1rem; line-height: 1.45;
}
.chat small {display: block; margin-top: .25rem; font-size: .75rem; color: #5b5159;}
.record {border: 1px solid #d3c1cc; border-radius: 8px; overflow-x: auto; color: #2a2228; font-size: .95rem;}
.record h3, .st-key-next h3 {
    margin: 0; padding: .6rem 1rem; background: #eee2ea; border-bottom: 1px solid #d3c1cc;
    color: #6b3f5e; font-size: .95rem; font-weight: 700;
}
.record .row {
    display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; padding: .65rem 1rem;
    border-top: 1px solid #ece2e8;
}
.record h3 + .row {border-top: 0;}
.record .facts {display: flex; flex-wrap: wrap; gap: .5rem 2.5rem; padding: .7rem 1rem; background: #f8f3f6;}
.record small {display: block; font-size: .8rem; color: #5b5159;}
.record .facts small, .record th {font-size: .8rem; font-weight: 700; color: #5b5159;}
.record table {width: 100%; border-collapse: collapse; margin: 0;}
.record th, .record td {text-align: left; vertical-align: top; padding: .5rem .6rem; border: 0; border-top: 1px solid #ece2e8;}
.record th:first-child, .record td:first-child {padding-left: 1rem;}
.record th, .record td:not(:first-child) {white-space: nowrap;}
.record .past {padding: .6rem 1rem; border-top: 1px solid #ece2e8;}
[class*="st-key-detail_"] [data-testid="stWidgetLabel"] p {font-weight: 600;}
[class*="st-key-detail_"] textarea {background: white; border: 1px solid #9d8a96; border-radius: 6px;}

.chat.mine {flex-direction: row-reverse;}
.chat.mine .initials {background: #6b3f5e; font-size: .75rem;}
.chat.mine .bubble {background: #eee2ea; border-radius: 1.25rem 1.25rem .25rem 1.25rem;}
.st-key-reply {gap: .6rem; width: calc(100% - 3rem); margin-left: 3rem;}
.st-key-bar {
    flex-wrap: nowrap !important; gap: .5rem; padding: .4rem .5rem .4rem .4rem; border: 1px solid #9d8a96;
    border-radius: 1.25rem; background: white;
}
.st-key-bar:focus-within {border-color: #6b3f5e; box-shadow: 0 0 0 1px #6b3f5e;}
.st-key-bar [data-testid="stTextArea"] {flex: 1; min-width: 0;}
.st-key-bar [data-testid="stTextArea"] div, .st-key-bar textarea {border: 0 !important; box-shadow: none !important;}
.st-key-bar button {border-radius: 1rem; white-space: nowrap;}
.st-key-reply:has(.mine) {width: 100%; margin-left: 0; align-items: flex-end;}
.st-key-next {border: 2px solid #6b3f5e; border-radius: 8px; padding: 0 1rem 1.1rem; gap: .9rem; overflow: hidden; background: white;}
.st-key-next h3 {margin: 0 -1rem; background: #6b3f5e; color: white;}
.st-key-next ol {margin: .8rem 0 0; padding-left: 1.3rem; color: #2a2228; line-height: 1.5;}
.st-key-next li {margin: .35rem 0; padding: 0;}
.st-key-next li b {color: #6b3f5e;}
.st-key-next li span {display: block; font-size: .875rem; color: #5b5159;}
.st-key-next li span b {color: #2a2228;}

.st-key-how {gap: 1.1rem; padding-bottom: 2rem;}
.st-key-how .record {background: white;}
.st-key-how {max-width: 1000px;}
.diagram > div {padding: 1rem; overflow-x: auto;}
.diagram img {display: block; width: 100%; min-width: 760px;}
.st-key-how .row small {flex: none;}
.inside {margin: .5rem 0 0; font-size: 1.05rem; font-weight: 700; color: #6b3f5e;}
[data-testid="stTab"] p {font-size: 1rem; font-weight: 600;}

/* On a phone, the send button goes under the text */
@media (max-width: 640px) {
    .st-key-bar {flex-direction: column !important; align-items: flex-end !important;}
    .st-key-bar [data-testid="stTextArea"] {width: 100%;}
    .st-key-reply {width: 100%; margin-left: 0;}
}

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
    return f"Born {short(date.fromisoformat(born))}" if born else "No birth date given"


def short(value: date) -> str:
    return f"{value:%m/%d/%Y}"


def plain(text: str) -> str:
    """Keeps a patient's punctuation from being read as formatting."""
    return re.sub(r"([\\`*_\[\]:$~#<>])", r"\\\1", text)


def show_list(runs: list[dict], chosen: str) -> None:
    """One colored group for each result."""
    done = st.session_state.decisions
    received = load_records().today  # every demo message arrives on the demo's pretend date
    for result, (name, _, _) in RESULTS.items():
        group = [run for run in runs if run["decision"]["result"] == result]
        if not group:
            continue
        with st.container(key=f"list_{result}"):
            st.html(f'<p class="group">{name}<span>{len(group)}</span></p>')
            for run in group:
                message_id = run["message_id"]
                mark = "✓ " if done.get(message_id) else ""
                if st.button(
                    f"**{mark}{run['from_name']}** :gray[{short(received)}] *{birth_date(run)}* {plain(run['message'])}", key=f"open_{message_id}",
                    width="stretch", type="primary" if message_id == chosen else "secondary",
                ):
                    st.session_state.chosen = message_id
                    st.rerun()


def stopped_medicines(run: dict) -> list[dict]:
    """What the patient said about stopping each medicine. Older saved results don't have this."""
    requests = run["investigation"]["facts"]["requests"]
    return [request["stopped"] for request in requests if request.get("stopped")]


def nurse_can_look(run: dict) -> bool:
    """True if stopping a medicine, and not because of symptoms, is the only thing that needs review."""
    decision = run["decision"]
    rules = {reason["rule"] for medicine in decision["medicines"] for reason in medicine["reasons"]}
    return (
        decision["result"] == "review"
        and not decision["message_reasons"]
        and "C11" in rules and rules <= {"C11", "R1", "P1"}
        and all(stopped["reason"] != "symptoms" for stopped in stopped_medicines(run))
    )


def next_steps(run: dict) -> list[tuple[str, str]]:
    """The suggested steps, in order. Symptoms and stopped medicines put a call or a nurse first."""
    decision = run["decision"]
    steps = NEXT_STEPS[decision["result"]]
    if decision["result"] != "review":
        return steps
    reasons = {stopped["reason"] for stopped in stopped_medicines(run)}
    first = [step for reason, step in STOPPED_STEPS.items() if reason in reasons]
    if any(reason["rule"] == "C1" for reason in decision["message_reasons"]) and TRIAGE_CALL not in first:
        first.insert(0, TRIAGE_CALL)
    phone = phone_number(run)
    if phone:
        first = [(action, f"{details} Their number is <b>{phone}</b>.") if action == TRIAGE_CALL[0] else (action, details)
                 for action, details in first]
    if nurse_can_look(run):
        steps = [("Send to clinician", "If the nurse has a concern, or to approve a renewal."), *steps[1:]]
    return first + steps


def show_message(run: dict) -> None:
    decision = run["decision"]
    name, _, action = RESULTS[decision["result"]]
    if nurse_can_look(run):
        action = "A nurse must look before anything happens."
    priority = " · High priority" if is_high_priority(run) else ""

    st.header(run["from_name"], anchor=False)
    phone = phone_number(run)
    st.caption(f"{birth_date(run)} · Phone {phone}" if phone else birth_date(run))
    st.html(f'<div class="result"><span>{name}{priority}</span>{action}</div>')
    initials = "".join(part[0] for part in run["from_name"].split()[:2]).upper()
    st.html(
        f"""<div class="chat"><div class="initials" aria-hidden="true">{html.escape(initials)}</div>
        <div class="bubble">{html.escape(run["message"])}<small>Received {short(load_records().today)}</small></div></div>"""
    )

    if decision["result"] != "urgent":  # the rules say to call, so there is no reply box
        show_reply(run, initials)
    show_reasons(run)
    show_record(run)
    show_next_steps(run, decision["result"])


def show_reply(run: dict, initials: str) -> None:
    """The reply, right under the patient's message: one box that starts with the suggested text."""
    message_id, draft = run["message_id"], run["draft"]
    action = "Gather more info" if run["decision"]["result"] == "info" else "Reply to patient"
    replies, done = st.session_state.replies, st.session_state.decisions.setdefault(message_id, [])
    with st.container(key="reply"):
        if action in done:
            st.html(
                f"""<div class="chat mine"><div class="initials" aria-hidden="true">You</div>
                <div class="bubble">{html.escape(replies[message_id])}<small>Sent in this demo only. No real message went out.</small></div></div>"""
            )
            if st.button("Change reply", key=f"change_{message_id}"):
                done.remove(action)
                st.rerun()
            return

        with st.container(key="bar", horizontal=True, vertical_alignment="bottom"):
            text = st.text_area(
                "Your reply", replies.get(message_id, draft["reply"] or ""), key=f"draft_{message_id}",
                height=72, label_visibility="collapsed", placeholder="Type your reply here",
            )
            send = st.empty()  # filled below, once we know if the patient is verified
        verified = show_verified(message_id)
        clicked = send.button("Send message", key=f"{action}_{message_id}", disabled=not verified, type="primary")
        if not draft["reply"]:
            st.caption(draft["staff_note"])
        if clicked and not text.strip():
            st.warning("Type a reply first.")
        elif clicked:
            replies[message_id] = text.strip()
            done.append(action)
            st.rerun()


def show_verified(message_id: str) -> bool:
    """The identity checkbox. Its answer is kept when staff open another message and come back."""
    key, verified = f"verified_{message_id}", st.session_state.verified
    st.session_state.setdefault(key, message_id in verified)
    checked = st.checkbox("I verified who this patient is", key=key)
    (verified.add if checked else verified.discard)(message_id)
    return checked


def patient_words(run: dict, rule: str) -> str:
    """The words behind a symptom rule, such as: "blood in my urine"."""
    if rule not in ("U1", "C1"):
        return ""
    investigation = run["investigation"]
    quotes = [s["quote"] for s in investigation["symptoms"] if s["emergency"] == (rule == "U1")]
    if quotes:
        return ": " + ", ".join(f'"{quote}"' for quote in quotes)
    if rule == "U1" and investigation["emergency_words"]:
        words = ", ".join(f'"{word}"' for word in investigation["emergency_words"])
        return f" (the safety word check flagged {words})"
    return ""


def show_reasons(run: dict) -> None:
    """A titled box with one plain row for each reason, in the patient's own words where we have them."""
    decision, draft = run["decision"], run["draft"]

    def row(reason: dict, about: str = "") -> str:
        text = f"<b>{html.escape(about)}:</b> " if about else ""
        return f"<div class='row'><span>{text}{html.escape(reason['text'] + patient_words(run, reason['rule']))}</span></div>"

    rows = [row(reason) for reason in decision["message_reasons"]]
    for request, medicine in zip(run["investigation"]["facts"]["requests"], decision["medicines"]):
        stopped = request.get("stopped")
        about = medicine["medicine"].capitalize()
        if len(decision["medicines"]) > 1:  # each medicine has its own result
            about += f" ({RESULTS[medicine['result']][0].lower()})"
        for reason in medicine["reasons"]:
            quote = f': "{stopped["quote"]}"' if reason["rule"] == "C11" and stopped else ""
            rows.append(row(reason | {"text": reason["text"] + quote}, about))
    for detail in draft["for_staff_only"]:
        rows.append(f"<div class='row'><span><b>Staff only, not in the reply:</b> {html.escape(detail)}</span></div>")
    st.html(f"<div class='record'><h3>{WHY[decision['result']]}</h3>{''.join(rows)}</div>")


def matching_patients(run: dict) -> list[Patient]:
    born = run["from_date_of_birth"]
    return load_records().find_patients(run["from_name"], date.fromisoformat(born) if born else None)


def phone_number(run: dict) -> str | None:
    """The phone number on the record, only if exactly one patient matches."""
    patients = matching_patients(run)
    return html.escape(patients[0].phone) if len(patients) == 1 and patients[0].phone else None


def show_record(run: dict) -> None:
    """The patient's record, only if the name and birth date match exactly one patient."""
    patients = matching_patients(run)
    if len(patients) != 1:
        st.markdown("No record shown, because the name and date of birth don't match one patient.")
        return

    patient, today = patients[0], load_records().today
    rows = "".join(prescription_row(prescription, today) for prescription in patient.prescriptions)
    st.html(
        f"""<div class="record"><h3>Patient record</h3>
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


def show_how_it_works(runs: list[dict]) -> None:
    """The second tab: a short explanation for anyone who wants to know how the sorting works."""
    with st.container(key="how"):
        picture = base64.b64encode((PROJECT / "docs" / "how-it-works.svg").read_bytes()).decode()
        st.html(f"""<div class="record diagram"><h3>How the agent loops and checks</h3>
            <div><img src="data:image/svg+xml;base64,{picture}" alt="{DIAGRAM_IN_WORDS}"></div></div>""")
        st.html(f"""<div class="record"><h3>From message to approval</h3>{"".join(
            f"<div class='row'><span><b>{number}. {name}</b> {text}</span><small>{who}</small></div>"
            for number, (name, who, text) in enumerate(HOW_IT_WORKS, start=1))}</div>""")
        st.html(f"""<div class="record"><h3>Why messages are ranked in this order</h3>{"".join(
            f"<div class='row'><span><b style='color: {RESULTS[key][1]}'>{place}. {RESULTS[key][0]}</b> {text}</span></div>"
            for place, (key, text) in enumerate(RANKING.items(), start=1))}
            <div class="past">If a message fits more than one group, the most serious one wins.</div></div>""")
        st.html(score_table())
        st.html('<h3 class="inside">Look inside one message</h3>')
        names = {run["message_id"]: f"{run['from_name']}: {run['message']}" for run in runs}
        picked = st.selectbox("Message", names, format_func=names.get, key="inside", label_visibility="collapsed")
        show_inside(next(run for run in runs if run["message_id"] == picked))
        st.markdown(f"The code, full rules and every test result are on [GitHub]({GITHUB}).")


def score_table() -> str:
    """Counts the scores from the saved results, so this page can't disagree with them."""
    rows = ""
    for model, name in MODELS_TESTED.items():
        with open(PROJECT / "evals" / "results" / f"test_{model}.csv", newline="") as file:
            results = list(csv.DictReader(file))
        urgent = [row for row in results if row["correct_result"] == "urgent"]
        right = sum(row["result_correct"] == "yes" for row in results)
        caught = sum(row["agent_result"] == "urgent" for row in urgent)
        cost = sum(float(row["cost_dollars"]) for row in results)
        rows += f"<tr><td><b>{name}</b></td><td>{right} of {len(results)}</td><td>{caught} of {len(urgent)}</td><td>${cost:.2f}</td></tr>"
    return f"""<div class="record"><h3>How it did on 100 new messages</h3>
        <table><tr><th>AI model</th><th>Right place</th><th>Urgent caught</th><th>Cost</th></tr>{rows}</table>
        <div class="past">This agent uses Sonnet 5.6. All the messages are made up, and each model ran once,
        so this does not prove it is safe for real patients. These scores are from before the rule about stopped medicines was added.</div></div>"""


def show_inside(run: dict) -> None:
    """The rules that applied and what the AI looked up for one message."""
    decision, investigation = run["decision"], run["investigation"]
    reasons = decision["message_reasons"] + [reason for m in decision["medicines"] for reason in m["reasons"]]
    st.markdown("**Rules that applied:** " + "; ".join(f"{reason['rule']} ({reason['text']})" for reason in reasons))
    if not investigation["lookups"]:
        st.markdown("**What the AI looked up:** nothing for this message")
    for lookup in investigation["lookups"]:
        asked = ", ".join(str(value) for value in lookup["inputs"].values())
        st.markdown(f"**The AI looked up:** {LOOKUPS.get(lookup['tool'], lookup['tool']).lower()}{f' ({asked})' if asked else ''}")
        st.json(lookup["found"], expanded=False)
    for check in investigation["failed_checks"]:
        st.markdown(f"**The double-check asked the AI to try again:** {check}")
    st.caption(f"Took {run['seconds']} seconds and cost ${run['cost']:.3f}.")


def show_next_steps(run: dict, result: str) -> None:
    """The suggested steps and the buttons for them. The reply has its own box under the message."""
    message_id = run["message_id"]
    steps = next_steps(run)
    suggested = steps[0][0]
    phone = phone_number(run)
    if result == "urgent" and phone:
        steps = [(suggested, f"Their number is <b>{phone}</b>. This could be an emergency.")]
    choices = ["Call the patient", "Send to clinician"] if result == "urgent" else ["Send to clinician", "Send to pharmacy"]
    choices += [action for action, _ in steps if action not in (*choices, "Reply to patient", "Gather more info")]
    choices.sort(key=lambda choice: choice != suggested)  # the suggested one comes first
    verified = message_id in st.session_state.verified
    done = st.session_state.decisions.setdefault(message_id, [])

    with st.container(key="next"):
        items = "".join(f"<li><b>{action}</b><span>{details}</span></li>" for action, details in steps)
        st.html(f"<h3>Suggested next steps</h3><ol>{items}</ol>")
        with st.container(horizontal=True):
            for choice in choices:
                blocked = choice == "Send to pharmacy" and (result != "pharmacy" or not verified)
                show_choice(message_id, choice, done, suggested, blocked)
        if any(choice in done for choice in choices):
            st.caption("Marked as done. Click a button again to undo it. Nothing was really sent.")
        if result == "pharmacy" and not verified:
            st.caption("Verify the patient under their message to turn on the pharmacy button.")
        elif result not in ("pharmacy", "urgent"):
            st.caption("The pharmacy button is off because our rules don't send this message straight there.")


def show_choice(message_id: str, choice: str, done: list[str], suggested: str, blocked: bool) -> None:
    label = f"✓ {choice}" if choice in done else choice
    kind = "primary" if choice == suggested else "secondary"
    if st.button(label, key=f"{choice}_{message_id}", disabled=blocked and choice not in done, type=kind):
        if choice in done:
            done.remove(choice)
        else:
            done.append(choice)
        st.rerun()


def main() -> None:
    st.set_page_config(page_title="Refill triage review", page_icon="💊", layout="wide")
    st.html(f"<style>{STYLE}</style>")
    runs = load_runs()
    st.session_state.setdefault("decisions", {})
    st.session_state.setdefault("replies", {})
    st.session_state.setdefault("verified", set())
    st.session_state.setdefault("chosen", runs[0]["message_id"])

    with st.container(key="title"):
        st.title("Refill triage review", anchor=False)
        st.html(
            '<p class="demo">Demo with made-up patients and saved results. Nothing is sent or approved. Not for medical use.</p>'
        )
    nurse, how = st.tabs(["Nurse's view", "How it works"])
    with nurse:
        show_nurse_view(runs)
    with how:
        show_how_it_works(runs)


def show_nurse_view(runs: list[dict]) -> None:
    counts = Counter(run["decision"]["result"] for run in runs)
    picked = st.pills(
        "Show", ["all", *RESULTS], default="all", key="show", label_visibility="collapsed",
        format_func=lambda key: f"All {len(runs)}" if key == "all" else f"{RESULTS[key][0]} {counts[key]}",
    )
    visible = [run for run in runs if picked in (None, "all", run["decision"]["result"])]
    shown = next((run for run in visible if run["message_id"] == st.session_state.chosen), visible[0])

    left, right = st.columns([2, 3], gap="medium")
    with left, st.container(key="messages"):
        show_list(visible, shown["message_id"])
        st.caption(f"{sum(map(bool, st.session_state.decisions.values()))} of {len(runs)} handled")
    with right, st.container(key=f"detail_{shown['decision']['result']}"):
        show_message(shown)


if __name__ == "__main__":
    main()
