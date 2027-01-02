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
    "urgent": "Why this was flagged urgent",
    "review": "Why this was flagged for review",
    "info": "Why this needs more info",
    "routine": "Why this is a routine renewal",
    "pharmacy": "Why this can go to the pharmacy",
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
        ("Send to pharmacy", "Refills remain. Check \"I verified this patient\" first."),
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
.stApp {--blue: #1f5582; --head: #dfe9f2; --pale: #f0f4f8; --chosen: #cfe0ef; --line: #b9c6d2; --soft: #52606d; background: #e8eef3;}
.stAppHeader {background: transparent;}
.stMainBlockContainer {max-width: 1440px; padding-top: 1rem; padding-bottom: 1rem;}
.stMainBlockContainer > [data-testid="stVerticalBlock"] {gap: 0;}
.stMainBlockContainer p, .stMainBlockContainer li {font-size: .875rem;}
h1, h2 {font-size: 1.25rem !important; line-height: 1.25 !important; font-weight: 600 !important; letter-spacing: 0 !important; padding: 0 !important;}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {color: var(--soft) !important; opacity: 1;}

/* Numbers and dates use the same font as everything else, with digits of equal width so they line up */
.stApp {font-variant-numeric: tabular-nums;}
.stApp p code {
    font-family: inherit !important;
    padding: 0 !important; background: none !important; color: inherit !important;
    font-size: inherit !important; font-weight: inherit !important;
}

/* The top bar and the tabs */
.st-key-title {gap: .15rem; padding: .7rem 1rem; background: var(--blue); border-radius: 6px 6px 0 0;}
.st-key-title h1, .demo {color: white !important;}
/* Streamlit's website adds its own links at the top right, which overlap the title bar, so they are hidden.
   "How it works" links to the code. The page can scroll far enough to clear the badges at the bottom right. */
[data-testid="stToolbarActions"] {display: none;}
.stTabs [role="tabpanel"]:has(.diagram) {padding-bottom: 3.5rem;}
[data-testid="stHeading"] [data-testid="stMarkdownContainer"] {margin-bottom: 0;}
.demo {margin: 0;}
.stTabs {border: 1px solid var(--line); border-top: 0; border-radius: 0 0 6px 6px; background: white; overflow: hidden;}
.stTabs [role="tablist"] {gap: 0; background: var(--head); border-bottom: 1px solid var(--line);}
[data-testid="stTab"] {padding: .5rem 1.1rem; height: auto; border-top: 3px solid transparent;}
[data-testid="stTab"][aria-selected="true"] {background: white; border-top-color: var(--blue);}
[data-testid="stTab"] p {font-size: .875rem; font-weight: 600;}
.stTabs [role="tabpanel"] {padding: 0;}
.stTabs [role="tabpanel"] > [data-testid="stVerticalBlock"] {gap: 0;}

/* The folders */
.st-key-folders {gap: 0; background: var(--pale);}
.st-key-show [role="radiogroup"] {display: grid; gap: 0; width: 100%; max-width: 100%;}
.st-key-show, .st-key-show > div {width: 100% !important; max-width: none;}
.st-key-show button {
    width: 100%; max-width: none; min-height: 0; margin: 0; padding: .55rem .9rem; border: 0 !important; border-bottom: 1px solid var(--line) !important;
    border-radius: 0 !important; background: transparent !important; color: #1f2933 !important;
}
.st-key-show button > div, .st-key-show button > div > span, .st-key-show button [data-testid="stMarkdownContainer"] {width: 100%; max-width: none;}
.st-key-show button p {display: flex; justify-content: space-between; width: 100%; color: inherit !important;}
.st-key-show button:hover {background: var(--head) !important;}
.st-key-show button[aria-checked="true"] {background: var(--blue) !important; color: white !important; font-weight: 600;}
.st-key-folders [data-testid="stCaptionContainer"] {padding: .6rem .9rem;}

/* The message list: a heading for each group, then one block for each message */
.st-key-messages, [class*="st-key-list_"] {gap: 0;}
.group {
    display: flex; justify-content: space-between; margin: 0; padding: .4rem .9rem; background: var(--head);
    border-bottom: 1px solid var(--line); color: var(--tone); font-weight: 600;
}
.group span {color: #1f2933; font-weight: 400;}
[class*="st-key-open_"] button {
    justify-content: flex-start; border: 0; border-bottom: 1px solid #e1e6eb; border-radius: 0; background: white;
    padding: .5rem .9rem; min-height: 0;
}
[class*="st-key-open_"] button:hover {background: var(--pale);}
[class*="st-key-open_"] button[kind="primary"] {background: var(--chosen);}
.stApp button:focus-visible {outline: 2px solid var(--blue) !important; outline-offset: -2px;}
[class*="st-key-open_"] button > div, [class*="st-key-open_"] button > div > span,
[class*="st-key-open_"] button [data-testid="stMarkdownContainer"], [class*="st-key-open_"] button p {width: 100%; max-width: 100%; min-width: 0;}
[class*="st-key-open_"] button p {display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 0 .6rem; text-align: left;}
[class*="st-key-open_"] button p > * {
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-style: normal; color: var(--soft) !important;
}
[class*="st-key-open_"] button p {align-items: baseline;}
[class*="st-key-open_"] button p > strong {font-size: 1rem; font-weight: 600; color: #1f2933 !important;}  /* the name stands out most */
[class*="st-key-open_"] button p > :nth-child(3) {font-size: .8125rem;}  /* the DOB is smaller */
[class*="st-key-open_"] button p > :nth-child(2) {font-size: .8125rem;}
[class*="st-key-open_"] button p > :nth-child(3), [class*="st-key-open_"] button p > :nth-child(4) {grid-column: 1 / 3;}

/* The opened message: who it is from, then the work */
[class*="st-key-detail_"] {display: block; background: white;}
.st-key-patient {gap: .3rem; padding: .8rem 1.25rem; background: var(--pale); border-bottom: 1px solid var(--line);}
/* The patient's name and DOB stay on screen while the message scrolls. A shadow appears once something slides under them. */
[class*="st-key-detail_"] {scroll-padding-top: 11rem;}
.who {padding: .5rem 1.25rem; background: var(--pale); border-bottom: 1px solid var(--line); color: #1f2933; font-size: .9375rem; line-height: 1.4;}
.who b {font-size: 1.0625rem; font-weight: 600;}
@keyframes lift {to {box-shadow: 0 4px 10px rgb(31 41 51 / .22);}}
@supports (animation-timeline: scroll()) {
    [class*="st-key-detail_"] > :has(> .st-key-patient), [class*="st-key-detail_"] > :has(> .st-key-backbar) {
        animation: lift linear both; animation-timeline: scroll(nearest); animation-range: 0 24px;
    }
}
.about {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(8.5rem, 1fr)); gap: .3rem 1rem;
    margin: 0 !important; padding: 0 !important; font-size: .875rem; color: #1f2933;
}
.about dt {color: var(--soft); font-weight: 400;}
.about dd {margin: 0;}
.st-key-work {gap: 1.1rem; padding: 1.1rem 1.25rem 3.75rem;}
/* The result and the reasons for it, together in one box */
.why {
    padding: .8rem 1rem; border: 1px solid color-mix(in srgb, var(--tone) 40%, white); border-radius: 6px;
    background: color-mix(in srgb, var(--tone) 7%, white); color: #1f2933; font-size: .875rem; line-height: 1.5;
}
.why h3 {margin: 0; padding: 0; color: #1f2933; font-size: 1rem; line-height: 1.4; font-weight: 600; letter-spacing: 0;}
.why h3 b {color: var(--tone); font-weight: 600;}
.why p {margin: .5rem 0 0; color: var(--soft);}
.why ul {margin: .1rem 0 0; padding-left: 1.1rem;}
.why li {margin: .1rem 0; padding: 0;}

/* Sections */
.record, .st-key-next {border: 1px solid var(--line); border-radius: 3px; background: white; color: #1f2933; font-size: .875rem; overflow: hidden;}
.record h3, .st-key-next h3 {
    margin: 0; padding: .7rem .8rem .3rem; color: #1f2933; font-size: 1rem; line-height: 1.4; font-weight: 600; letter-spacing: 0;
}
.record .row {
    display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; padding: .55rem .8rem; border-top: 1px solid #e1e6eb;
}
.record h3 + .row {border-top: 0;}
.from {margin: 0 0 .4rem; padding: 0; color: #1f2933; font-size: 1rem; line-height: 1.4; font-weight: 600; letter-spacing: 0;}
.words mark {padding: 0 .1rem; border-bottom: 2px solid var(--tone); background: color-mix(in srgb, var(--tone) 16%, white); color: inherit;}
.message {display: grid; grid-template-columns: auto minmax(0, 1fr); align-items: end; gap: .25rem .5rem;}
.message .note {grid-column: 2; padding-left: .25rem;}
.note {display: block; color: var(--soft); font-size: .8125rem; line-height: 1.4;}
.sent + .note {margin-top: .25rem; padding-right: .25rem; text-align: right;}
.message .initials {
    flex: none; display: grid; place-items: center; width: 2.25rem; height: 2.25rem; border-radius: 50%;
    background: var(--soft); color: white; font-size: .875rem; font-weight: 600;
}
.words {  /* a text bubble, so it's clear the patient wrote this */
    width: fit-content; max-width: 88%; padding: .6rem .95rem; border-radius: 1.1rem 1.1rem 1.1rem .2rem;
    background: #e1ebf4; color: #1f2933; font-size: 1rem; line-height: 1.45; overflow-wrap: anywhere;
}
.record small {display: block; font-size: .875rem; color: var(--soft);}
.record .medicine {padding: .65rem .8rem; border-bottom: 1px solid #e1e6eb;}
.record .facts {display: grid; grid-template-columns: repeat(auto-fit, minmax(7.5rem, 1fr)); gap: .4rem 1rem; margin-top: .4rem;}
.record .past {padding: .6rem .8rem;}
.record table {width: 100%; border-collapse: collapse; margin: 0;}
.record th, .record td {text-align: left; vertical-align: top; padding: .45rem .8rem; border: 0; border-bottom: 1px solid #e1e6eb; white-space: nowrap; font-size: .875rem;}
.record th {font-weight: 600; color: var(--soft);}
.scores {overflow-x: auto;}

.st-key-next {gap: .7rem; padding: 0 .8rem .8rem;}
.st-key-next h3 {margin: 0 -.8rem;}
/* The reply works like texting: a rounded bar with Send beside it, then a blue bubble on the right */
.st-key-reply {gap: .5rem;}
.st-key-reply .from {margin: 0;}
.st-key-replyhead {align-items: center; justify-content: space-between; gap: .25rem 1rem;}
.st-key-replyhead > * {flex: none; width: auto !important;}
.st-key-replyhead label p {font-size: .875rem;}
.st-key-bar {
    flex-wrap: nowrap !important; gap: .4rem; padding: .2rem .25rem .2rem .4rem; border: 1px solid #8895a1;
    border-radius: 1.5rem; background: white;
}
.st-key-bar:focus-within {border-color: var(--blue); box-shadow: 0 0 0 1px var(--blue);}
.st-key-bar > :first-child {flex: 1 1 0 !important; min-width: 0;}
.st-key-bar > :last-child {flex: none;}
.st-key-bar [data-testid="stTextArea"] div, .st-key-bar textarea {border: 0 !important; box-shadow: none !important; background: transparent !important;}
.st-key-bar textarea {min-height: 0 !important; padding: .35rem .5rem !important; font-size: 1rem; line-height: 1.4; resize: none;}
@supports (field-sizing: content) {.st-key-bar textarea {field-sizing: content; height: auto !important; max-height: 12rem;}}
.st-key-bar [data-testid="InputInstructions"] {display: none;}  /* this hint would cover the text */
.st-key-work .st-key-bar button {min-height: 2.1rem; padding: .2rem .8rem; border-radius: 1.25rem; white-space: nowrap;}
.sent {
    width: fit-content; max-width: 88%; margin: 0 0 0 auto; padding: .6rem .95rem; border-radius: 1.1rem 1.1rem .2rem 1.1rem;
    background: var(--blue); color: white; font-size: 1rem; line-height: 1.45; overflow-wrap: anywhere;
}
.st-key-changed {align-items: flex-end;}
.st-key-work button {border-radius: 3px;}
.st-key-next {border-color: var(--blue);}
.st-key-next h3 {padding: .4rem .8rem; background: var(--blue); color: white;}
/* In an opened message, the record is a box with a title bar */
.st-key-work .record h3 {padding: .4rem .8rem; background: var(--head); border-bottom: 1px solid var(--line);}
.st-key-next ol {margin: .6rem 0 0; padding-left: 1.3rem; line-height: 1.5;}
.st-key-next li {margin: .3rem 0; padding: 0;}
.st-key-next li b {font-weight: 600;}
.st-key-next li span {display: block; color: var(--soft);}
.st-key-next li span b {color: #1f2933;}

.st-key-how {gap: 1rem; padding: 1rem;}
.diagram > div {padding: 1rem; overflow-x: auto;}
.diagram img {display: block; width: 100%; max-width: 1100px; min-width: 966px; margin: 0 auto;}
.st-key-how .row small {flex: none;}
.inside {margin: .5rem 0 0; padding: 0; font-size: 1rem; font-weight: 600; color: #1f2933;}

/* On a computer: folders, list and message side by side. The list and the message scroll on their own */
@media (min-width: 769px) {
    .st-key-inbox {
        display: grid; grid-template-columns: 180px 340px minmax(0, 1fr); grid-template-rows: minmax(0, 1fr); gap: 0;
        flex: none; height: calc(100vh - 9.5rem); min-height: 30rem;
    }
    .st-key-inbox > * {min-height: 0; height: 100%;}
    .st-key-folders, .st-key-messages, [class*="st-key-detail_"] {flex: none; height: 100%; flex-wrap: nowrap;}
    .st-key-messages, [class*="st-key-detail_"] {overflow-y: auto; border-left: 1px solid var(--line);}
    .st-key-messages > * {flex-shrink: 0;}
    [class*="st-key-detail_"] > :has(> .st-key-backbar) {display: none;}
    [class*="st-key-detail_"] > :has(> .st-key-patient) {position: sticky; top: 0; z-index: 2;}
}

/* On a tablet, the folders become a row above the list */
@media (min-width: 769px) and (max-width: 1040px) {
    .st-key-inbox {grid-template-columns: 270px minmax(0, 1fr); grid-template-rows: auto minmax(0, 1fr);}
    .st-key-inbox > :first-child {grid-column: 1 / 3; height: auto;}
    .st-key-folders {flex-direction: row; align-items: center; height: auto; border-bottom: 1px solid var(--line);}
    .st-key-folders > * {flex: none; width: auto !important;}
    .st-key-show [role="radiogroup"] {display: flex; flex-wrap: nowrap;}
    .st-key-show button {flex: none; width: auto; padding: .5rem .5rem; border-bottom: 0 !important; border-right: 1px solid var(--line) !important;}
    .st-key-show button p {gap: .4rem; white-space: nowrap;}
    .st-key-folders [data-testid="stCaptionContainer"] {padding: 0 .6rem; white-space: nowrap;}
    .st-key-messages {border-left: 0;}
}

/* On a phone, the list comes first and an opened message covers the screen (see PHONE_OPEN and PHONE_LIST) */
@media (max-width: 768px) {
    .stMainBlockContainer {padding: 0 0 4rem;}
    .st-key-title, .stTabs {border-radius: 0; border-left: 0; border-right: 0;}
    .st-key-inbox {gap: 0;}
    .st-key-show [role="radiogroup"] {grid-template-columns: 1fr 1fr;}
    .st-key-show button:nth-of-type(odd) {border-right: 1px solid var(--line) !important;}
    [class*="st-key-detail_"] {position: fixed; inset: 0; z-index: 999999; overflow-y: auto; overscroll-behavior: contain;}
    [class*="st-key-detail_"] > :has(> .st-key-backbar) {position: sticky; top: 0; z-index: 2;}
    .st-key-backbar {gap: 0; background: var(--blue);}
    .st-key-backbar > :first-child {padding: .4rem .5rem;}
    /* The pinned line has the name and DOB, so the part that scrolls away leaves them out */
    .st-key-patient [data-testid="stHeading"], .st-key-patient .about > :first-child {display: none;}
    .st-key-patient:has(.about > :only-child) {display: none;}
    [class*="st-key-detail_"] > :has(> .st-key-patient) {animation: none;}
    .st-key-backbar button {border: 0; background: transparent; color: white;}
    .st-key-backbar button p {font-size: 1rem; font-weight: 600;}
}
""" + "".join(
    f".st-key-list_{key}, [class*=st-key-detail_{key}_] {{--tone: {color};}}" for key, (_, color, _) in RESULTS.items()
)
PHONE_LIST = '@media (max-width: 768px) {[class*="st-key-detail_"] {display: none !important;}}'
PHONE_OPEN = "@media (max-width: 768px) {.stApp {overflow: hidden;}}"
ICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="6" fill="#1f5582"/>'
    '<path d="M11 25V7h6.5a5 5 0 0 1 0 10H11m6 0 5 8" fill="none" stroke="#fff" stroke-width="3.4"/></svg>'
)


def load_runs() -> list[dict]:
    order = list(RESULTS)
    runs = json.loads(SAVED.read_text())
    return sorted(
        runs, key=lambda run: (order.index(run["decision"]["result"]), not is_high_priority(run), run["message_id"])
    )


def is_high_priority(run: dict) -> bool:
    return any(medicine["high_priority"] for medicine in run["decision"]["medicines"])


def short(value: date) -> str:
    return f"{value:%m/%d/%Y}"


def data(value: str) -> str:
    """Shows a number or date in the same-width font. Words such as "Not on record" stay normal."""
    return f'<span class="data">{value}</span>' if any(letter.isdigit() for letter in value) else value


def is_handled(run: dict) -> bool:
    """True once staff acted on a message. A reply alone is not enough for an urgent one, because they need a call."""
    done = st.session_state.decisions.get(run["message_id"], [])
    return any(action != "Reply to patient" or run["decision"]["result"] != "urgent" for action in done)


def plain(text: str) -> str:
    """Keeps a patient's punctuation from being read as formatting."""
    return re.sub(r"([\\`*_\[\]:$~#<>])", r"\\\1", text)


def show_list(runs: list[dict], chosen: str) -> None:
    """A heading for each group, most serious first, then one block for each message."""
    received = load_records().today  # every demo message arrives on the demo's pretend date
    for result, (name, _, _) in RESULTS.items():
        group = [run for run in runs if run["decision"]["result"] == result]
        if not group:
            continue
        with st.container(key=f"list_{result}"):
            st.html(f'<p class="group">{name}<span class="data">{len(group)}</span></p>')
            for run in group:
                message_id, born = run["message_id"], run["from_date_of_birth"]
                mark = "✓ " if is_handled(run) else ""
                birthday = f"DOB: `{short(date.fromisoformat(born))}`" if born else "DOB: not given"
                if st.button(
                    f"**{mark}{run['from_name']}** *{received:%b} {received.day}* *{birthday}* *{plain(run['message'])}*",
                    key=f"open_{message_id}", width="stretch", type="primary" if message_id == chosen else "secondary",
                ):
                    st.session_state.chosen = message_id
                    st.session_state.opened = True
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

    with st.container(key="patient"):
        show_patient(run)
    with st.container(key="work"):
        show_reasons(run, name + priority, action)
        st.html(
            f"""<div class="message"><span class="initials" aria-hidden="true">{initials(run["from_name"])}</span>
            <div class="words" role="group" aria-label="Message from {html.escape(run["from_name"])}">{highlighted(run)}</div>
            <small class="note">Received {data(short(load_records().today))}</small></div>"""
        )
        show_reply(run)
        show_record(run)
        show_next_steps(run, decision["result"])


def show_patient(run: dict) -> None:
    """Who the message is from. The record's details show only if exactly one patient matches."""
    born = run["from_date_of_birth"]
    details = [("DOB", data(short(date.fromisoformat(born))) if born else "Not given")]
    patients = matching_patients(run)
    if len(patients) == 1:
        patient = patients[0]
        if patient.phone:
            details.append(("Phone", data(html.escape(patient.phone))))
        details.append(("Preferred pharmacy", html.escape(patient.pharmacy)))
        details.append(("Last appointment", data(day(patient.last_appointment))))
    st.header(run["from_name"], anchor=False)
    st.html('<dl class="about">' + "".join(f"<div><dt>{name}</dt><dd>{value}</dd></div>" for name, value in details) + "</dl>")


def show_reply(run: dict) -> None:
    """The reply, right under the patient's message. It starts with the suggested text, or empty if there is none."""
    message_id, draft = run["message_id"], run["draft"]
    action = "Gather more info" if run["decision"]["result"] == "info" else "Reply to patient"
    replies, done = st.session_state.replies, st.session_state.decisions.setdefault(message_id, [])
    with st.container(key="reply"):
        with st.container(key="replyhead", horizontal=True):
            st.html("<h3 class='from'>Your reply</h3>")
            verified = show_verified(message_id)
        if action in done:
            st.html(
                f"""<div class="sent" role="group" aria-label="Your reply">{html.escape(replies[message_id])}</div>
                <small class="note">Sent in this demo only. No real message went out.</small>"""
            )
            with st.container(key="changed"):
                if st.button("Change reply", key=f"change_{message_id}"):
                    done.remove(action)
                    st.rerun()
            return

        with st.container(key="bar", horizontal=True, vertical_alignment="bottom"):
            text = st.text_area(
                "Your reply", replies.get(message_id, draft["reply"] or ""), key=f"draft_{message_id}",
                height="content", label_visibility="collapsed", placeholder="Type your reply",
            )
            clicked = st.button("Send", key=f"{action}_{message_id}", disabled=not verified, type="primary")
        if not draft["reply"]:
            st.caption(draft["staff_note"])
        if clicked and not text.strip():
            st.warning("Type a reply first.")
        elif clicked:
            replies[message_id] = text.strip()
            done.append(action)
            st.rerun()


def show_verified(message_id: str) -> bool:
    """A small check that staff confirmed who the patient is. Sending a reply or going to the pharmacy waits for it."""
    key, verified = f"verified_{message_id}", st.session_state.verified
    st.session_state.setdefault(key, message_id in verified)
    checked = st.checkbox("I verified this patient", key=key)
    (verified.add if checked else verified.discard)(message_id)
    return checked


def initials(name: str) -> str:
    """The first letters of the first and last name, such as PJ for Paul Jensen."""
    parts = name.split()
    return html.escape("".join(part[0] for part in dict.fromkeys(parts[:1] + parts[-1:])).upper())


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


def highlighted(run: dict) -> str:
    """The patient's message, with the words behind the result marked."""
    investigation = run["investigation"]
    words = [symptom["quote"] for symptom in investigation["symptoms"]]
    words += [stopped["quote"] for stopped in stopped_medicines(run)]
    if not words and run["decision"]["result"] == "urgent":
        words = investigation["emergency_words"]
    message = html.escape(run["message"])
    parts = [re.escape(html.escape(word)) for word in sorted(words, key=len, reverse=True) if word.strip()]
    return re.sub("|".join(parts), lambda found: f"<mark>{found[0]}</mark>", message, flags=re.IGNORECASE) if parts else message


def show_reasons(run: dict, result: str, action: str) -> None:
    """One box with the result, what it means and each reason, in the patient's own words where we have them."""
    decision, draft = run["decision"], run["draft"]

    def row(reason: dict, about: str = "") -> str:
        text = f"<b>{html.escape(about)}:</b> " if about else ""
        return f"<li>{text}{html.escape(reason['text'] + patient_words(run, reason['rule']))}</li>"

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
        rows.append(f"<li><b>Staff only, not in the reply:</b> {html.escape(detail)}</li>")
    st.html(
        f"<div class='why'><h3><b>{result}.</b> {action}</h3><p>{WHY[decision['result']]}:</p><ul>{''.join(rows)}</ul></div>"
    )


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
        f"""<div class="record"><h3>Check patient record</h3>{rows}
        <div class="past"><small>Past requests</small>{past_requests(patient)}</div></div>"""
    )


def prescription_row(prescription: Prescription, today: date) -> str:
    notes = [html.escape(f"For {prescription.used_for}")]
    if prescription.controlled:
        notes.append(f"Controlled, Schedule {prescription.schedule}" if prescription.schedule else "Controlled")
    if prescription.lab:
        overdue = " (overdue)" if prescription.lab.is_overdue(today) else ""
        notes.append(f"{html.escape(prescription.lab.name)} test: {data(day(prescription.lab.last_done))}{overdue}")
    supply = f"<small>{data(str(prescription.days_supplied))}-day supply</small>" if prescription.days_supplied else ""
    facts = [
        ("Last filled", data(day(prescription.last_filled)) + supply),
        ("Days left", data(known(prescription.days_left(today))) + f"<small>as of {today:%b} {today.day}</small>"),
        ("Refills left", data(known(prescription.refills_left))),
        ("Expires", data(day(prescription.expires))),
    ]
    return (
        f"<div class='medicine'><b>{html.escape(prescription.drug.capitalize())} {html.escape(prescription.strength)}</b>"
        + "".join(f"<small>{note}</small>" for note in notes)
        + "<div class='facts'>" + "".join(f"<div><small>{name}</small>{value}</div>" for name, value in facts) + "</div></div>"
    )


def past_requests(patient: Patient) -> str:
    requests = [item for item in json.loads(PAST_REQUESTS.read_text()) if item["patient_id"] == patient.patient_id]
    if not requests:
        return "None on record"
    return "<br>".join(
        f"{data(day(date.fromisoformat(item['date'])))}: "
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
        st.html(f"""<div class="record diagram"><h3>How a message is checked</h3>
            <div><img src="data:image/svg+xml;base64,{picture}" alt="{DIAGRAM_IN_WORDS}"></div></div>""")
        st.html(f"""<div class="record"><h3>Steps from message to approval</h3>{"".join(
            f"<div class='row'><span><b>{number}. {name}</b> {text}</span><small>{who}</small></div>"
            for number, (name, who, text) in enumerate(HOW_IT_WORKS, start=1))}</div>""")
        st.html(f"""<div class="record"><h3>Message priority order</h3>{"".join(
            f"<div class='row'><span><b style='color: {RESULTS[key][1]}'>{place}. {RESULTS[key][0]}</b> {text}</span></div>"
            for place, (key, text) in enumerate(RANKING.items(), start=1))}
            <div class="past">If a message fits more than one group, the most serious one wins.</div></div>""")
        st.html(score_table())
        st.html('<h3 class="inside">Inspect one message</h3>')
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
    return f"""<div class="record scores"><h3>Test results on 100 messages</h3>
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
    st.caption(f"Took `{run['seconds']}` seconds and cost `${run['cost']:.3f}`.")


def show_next_steps(run: dict, result: str) -> None:
    """The suggested steps and the buttons for them. The reply has its own box under the message."""
    message_id = run["message_id"]
    steps = next_steps(run)
    suggested = steps[0][0]
    phone = phone_number(run)
    if result == "urgent" and phone:
        steps = [(suggested, f"Their number is <b>{phone}</b>. This could be an emergency.")]
    choices = ["Call the patient", "Send to clinician"] if result == "urgent" else ["Send to clinician"]
    choices += [action for action, _ in steps if action not in (*choices, "Reply to patient", "Gather more info")]
    choices.sort(key=lambda choice: choice != suggested)  # the suggested one comes first
    done = st.session_state.decisions.setdefault(message_id, [])

    with st.container(key="next"):
        items = "".join(f"<li><b>{action}</b><span>{details}</span></li>" for action, details in steps)
        st.html(f"<h3>Choose next step for {html.escape(run['from_name'])}</h3><ol>{items}</ol>")
        with st.container(horizontal=True):
            for choice in choices:
                blocked = choice == "Send to pharmacy" and message_id not in st.session_state.verified
                show_choice(message_id, choice, done, suggested, blocked)
        if any(choice in done for choice in choices):
            st.caption("Marked as done. Click a button again to undo it. Nothing was really sent.")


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
    st.set_page_config(page_title="Review refill messages", page_icon=ICON, layout="wide")
    st.html(f"<style>{STYLE}</style>")
    runs = load_runs()
    st.session_state.setdefault("verified", set())
    st.session_state.setdefault("decisions", {})
    st.session_state.setdefault("replies", {})
    st.session_state.setdefault("chosen", runs[0]["message_id"])
    st.session_state.setdefault("opened", False)  # only phones use this: is a message covering the list?

    with st.container(key="title"):
        st.title("Review refill messages", anchor=False)
        st.html(
            '<p class="demo">Demo with made-up patients and saved results. Nothing is sent or approved. Not for medical use.</p>'
        )
    nurse, how = st.tabs(["Nurse's view", "How it works"])
    with nurse:
        show_nurse_view(runs)
    with how:
        show_how_it_works(runs)


def show_nurse_view(runs: list[dict]) -> None:
    """Three parts side by side: folders, the message list and the opened message."""
    counts = Counter(run["decision"]["result"] for run in runs)
    st.html(f"<style>{PHONE_OPEN if st.session_state.opened else PHONE_LIST}</style>")
    with st.container(key="inbox"):
        with st.container(key="folders"):
            picked = st.pills(
                "Show", ["all", *RESULTS], default="all", key="show", label_visibility="collapsed",
                format_func=lambda key: f"All `{len(runs)}`" if key == "all" else f"{RESULTS[key][0]} `{counts[key]}`",
            )
            st.caption(f"`{sum(map(is_handled, runs))}` of `{len(runs)}` handled")
        visible = [run for run in runs if picked in (None, "all", run["decision"]["result"])]
        shown = next((run for run in visible if run["message_id"] == st.session_state.chosen), visible[0])
        with st.container(key="messages"):
            show_list(visible, shown["message_id"])
        with st.container(key=f"detail_{shown['decision']['result']}_{shown['message_id']}"):
            with st.container(key="backbar"):
                if st.button("← Back to list", key="back"):
                    st.session_state.opened = False
                    st.rerun()
                born = shown["from_date_of_birth"]
                born = data(short(date.fromisoformat(born))) if born else "not given"
                st.html(
                    f"""<div class="who" role="heading" aria-level="2"><b>{html.escape(shown["from_name"])}</b>
                    · DOB {born}</div>"""
                )
            show_message(shown)


if __name__ == "__main__":
    main()
