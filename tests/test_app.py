"""Opens the review page without a browser and clicks through it. Free: it never calls the AI."""

import html
import json
import subprocess
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from evals.run import read_csv, SETS

PROJECT = Path(__file__).parent.parent
RUNS = json.loads((PROJECT / "examples" / "saved_runs.json").read_text())


@pytest.fixture
def page():
    page = AppTest.from_file(str(PROJECT / "app.py"), default_timeout=20).run()
    assert not page.exception
    return page


def text_on(page):
    parts = [*page.markdown, *page.success, *page.caption, *page.get("html")]
    text = " ".join(html.unescape(getattr(part, "value", None) or part.proto.body) for part in parts)
    return text.replace("<mark>", "").replace("</mark>", "")


def test_urgent_is_first_and_has_no_draft(page):
    assert "Call this patient now" in text_on(page)
    assert page.text_area[0].value == ""


@pytest.mark.parametrize("run", RUNS, ids=lambda run: run["message_id"])
def test_every_message_opens(page, run):
    page.button(key=f"open_{run['message_id']}").click().run()
    assert not page.exception
    assert run["message"] in text_on(page)


@pytest.mark.parametrize("result", ["urgent", "review", "info", "routine", "pharmacy"])
def test_each_group_shows_only_its_own_messages(page, result):
    page.session_state["show"] = result
    page.run()
    assert not page.exception
    listed = {button.key.removeprefix("open_") for button in page.button if button.key.startswith("open_")}
    assert listed == {run["message_id"] for run in RUNS if run["decision"]["result"] == result}


def test_sending_a_reply_needs_a_verified_patient(page):
    page.button(key="open_T035").click().run()
    assert page.button(key="Gather more info_T035").disabled
    page.checkbox(key="verified_T035").check().run()
    page.button(key="Gather more info_T035").click().run()
    assert page.button(key="change_T035")
    assert "`1` of `17` handled" in text_on(page)


def test_staff_can_mark_two_steps_and_undo_one(page):
    page.button(key="open_T076").click().run()
    page.button(key="Send to clinician_T076").click().run()
    assert page.button(key="Reply to patient_T076").disabled
    page.checkbox(key="verified_T076").check().run()
    page.button(key="Reply to patient_T076").click().run()
    assert page.session_state["decisions"]["T076"] == ["Send to clinician", "Reply to patient"]
    page.button(key="Send to clinician_T076").click().run()
    assert page.session_state["decisions"]["T076"] == ["Reply to patient"]


@pytest.mark.parametrize("message_id, suggested", [
    ("T090", "Call the patient"), ("T076", "Call the patient to triage"), ("T035", "Gather more info"),
    ("T018", "Send to clinician"), ("T003", "Send to pharmacy"),
])
def test_only_the_suggested_step_stands_out(page, message_id, suggested):
    page.button(key=f"open_{message_id}").click().run()
    assert "Choose next step" in text_on(page)
    buttons = [b for b in page.button if b.key.endswith(f"_{message_id}") and not b.key.startswith("open_")]
    primary = [b.key for b in buttons if b.proto.type == "primary" and b.label != "Send"]
    if suggested == "Gather more info":  # that step is the reply bar itself
        assert not primary and page.button(key=f"{suggested}_{message_id}").label == "Send"
    else:
        assert primary == [f"{suggested}_{message_id}"]


def test_staff_can_write_their_own_reply(page):
    page.button(key="open_T076").click().run()
    assert page.text_area(key="draft_T076").value  # the suggested text is already there
    page.text_area(key="draft_T076").set_value("").run()
    assert page.button(key="Reply to patient_T076").disabled
    page.checkbox(key="verified_T076").check().run()
    page.button(key="Reply to patient_T076").click().run()
    assert page.warning[0].value == "Type a reply first."
    page.text_area(key="draft_T076").set_value("We got your message <b>today</b>.").run()
    page.button(key="Reply to patient_T076").click().run()
    shown = " ".join(part.proto.body for part in page.get("html"))
    assert "We got your message &lt;b&gt;today&lt;/b&gt;." in shown  # typed symbols stay plain text
    # the reply is still there after opening another message
    page.button(key="open_T035").click().run()
    page.button(key="open_T076").click().run()
    assert "We got your message <b>today</b>." in text_on(page)


def test_phones_open_a_message_and_go_back_to_the_list(page):
    assert not page.session_state["opened"]  # phones start on the list
    page.button(key="open_T035").click().run()
    assert page.session_state["opened"]
    page.button(key="back").click().run()
    assert not page.session_state["opened"] and page.session_state["chosen"] == "T035"


@pytest.mark.parametrize("run", RUNS, ids=lambda run: run["message_id"])
def test_the_pinned_line_and_next_step_name_the_open_patient(page, run):
    page.button(key=f"open_{run['message_id']}").click().run()
    shown = text_on(page)
    pinned = shown.split('class="who"')[1].split("</div>")[0]
    assert f"<b>{run['from_name']}</b>" in pinned
    year, month, day = (run["from_date_of_birth"] or "--").split("-")
    assert (f"{month}/{day}/{year}" if year else "not given") in pinned
    assert f"Choose next step for {run['from_name']}" in shown


def test_initials_come_from_the_first_and_last_name():
    import app

    assert [app.initials(name) for name in ("Paul Jensen", "Ana Maria Lopez", "Cher", "")] == ["PJ", "AL", "C", ""]


def test_an_urgent_reply_starts_empty_and_still_needs_a_call(page):
    page.button(key="open_T090").click().run()
    assert page.text_area(key="draft_T090").value == ""
    page.text_area(key="draft_T090").set_value("We are calling you now.").run()
    assert page.button(key="Reply to patient_T090").disabled
    page.checkbox(key="verified_T090").check().run()
    page.button(key="Reply to patient_T090").click().run()
    assert "We are calling you now." in text_on(page) and "`0` of `17` handled" in text_on(page)
    page.button(key="Call the patient_T090").click().run()
    assert "`1` of `17` handled" in text_on(page)


def test_the_record_shows_history_and_pharmacy(page):
    page.button(key="open_T035").click().run()
    shown = text_on(page)
    for detail in ["Rite Aid, 5th St", "Jul 28, 2026", "Amlodipine 5 mg", "Losartan 50 mg", "Nov 17, 2026</span>: Losartan"]:
        assert detail in shown


def test_each_medicine_shows_its_own_result(page):
    page.button(key="open_T085").click().run()
    assert "Why this was flagged for review" in text_on(page)
    assert "Lisinopril (routine renewal):" in text_on(page)
    assert "Hydrochlorothiazide (needs review):" in text_on(page)


def test_the_list_shows_the_message_date_and_birth_date(page):
    label = page.button(key="open_T035").label
    assert label.startswith("**Tom Becker** *Dec 15* *DOB: `07/05/1963`*")


def test_reasons_use_the_patients_words_and_no_rule_codes(page):
    page.button(key="open_T076").click().run()
    reasons = next(part.proto.body for part in page.get("html") if "Why this was flagged for review" in part.proto.body)
    assert "noticed some blood in my urine yesterday" in reasons
    assert "C1" not in reasons


def test_the_words_behind_the_result_are_marked(page):
    page.button(key="open_T076").click().run()
    shown = " ".join(part.proto.body for part in page.get("html"))
    assert "<mark>noticed some blood in my urine yesterday</mark>" in shown
    assert "Message from Paul Jensen" in shown and "Your reply" in shown


def test_urgent_messages_show_a_phone_number(page):
    page.button(key="open_T090").click().run()
    assert "Their number is <b>(555) 555-0116</b>" in text_on(page)


def test_how_it_works_shows_the_real_scores(page):
    shown = text_on(page)
    for row in ["Opus 5.6</b></td><td>99 of 100</td><td>12 of 12", "Haiku 5.5</b></td><td>91 of 100</td><td>12 of 12"]:
        assert row in shown


def test_the_diagram_matches_the_real_limits(page):
    from refill_agent.agent import MAX_LOOKUPS, MAX_RETRIES

    picture = (PROJECT / "docs" / "how-it-works.svg").read_text()
    assert f"up to {MAX_LOOKUPS} lookups" in picture
    assert MAX_RETRIES == 1 and "try again, one time" in picture
    assert "How a message is checked" in text_on(page)


def test_the_ai_never_sees_phone_numbers():
    from refill_agent.records import load_records

    phones = [patient.phone for patient in load_records().patients]
    assert len(set(phones)) == len(phones) and all(phone.startswith("(555) 555-01") for phone in phones)
    assert not any(phone in json.dumps(RUNS) for phone in phones)
    assert "phone" not in (PROJECT / "refill_agent" / "tools.py").read_text()


def test_a_stopped_medicine_starts_with_the_nurse(page):
    page.button(key="open_S03").click().run()
    shown = text_on(page)
    assert "A nurse must look before anything happens." in shown
    assert 'forgot or chose to: "stopped my atorvastatin cuz i felt fine without it"' in shown
    page.button(key="Check if it's okay to restart_S03").click().run()
    assert page.session_state["decisions"]["S03"] == ["Check if it's okay to restart"]


def review(*rules, stopped=None, symptom=False):
    """A saved result for Maria Santos that needs review."""
    return {
        "from_name": "Maria Santos", "from_date_of_birth": "1968-04-12",
        "investigation": {"facts": {"requests": [{"stopped": stopped and {"quote": "i stopped", "reason": stopped}}]}},
        "decision": {
            "result": "review",
            "message_reasons": [{"rule": "C1", "text": ""}] if symptom else [],
            "medicines": [{"reasons": [{"rule": rule, "text": ""} for rule in rules]}],
        },
    }


@pytest.mark.parametrize("run, steps, nurse", [
    (review("C11", stopped="choice"), ["Check if it's okay to restart", "Send to clinician"], True),
    (review("C11", stopped="unclear"), ["Ask why they stopped", "Send to clinician"], True),
    (review("C11", stopped="symptoms"), ["Call the patient to triage", "Send to clinician"], False),
    (review("C11", stopped="symptoms", symptom=True), ["Call the patient to triage", "Send to clinician"], False),
    (review("C11", stopped="choice", symptom=True),
     ["Call the patient to triage", "Check if it's okay to restart", "Send to clinician"], False),
    (review("C2", "C11", stopped="choice"), ["Check if it's okay to restart", "Send to clinician"], False),
    (review("R1", symptom=True), ["Call the patient to triage", "Send to clinician"], False),
    (review("C2"), ["Send to clinician"], False),
])
def test_what_staff_do_first(run, steps, nurse):
    import app

    assert [action for action, _ in app.next_steps(run)] == [*steps, "Reply to patient"]
    assert app.nurse_can_look(run) == nurse


def test_no_record_opens_without_a_match():
    def one_message():
        import app

        app.show_record({"from_name": "Tom Becker", "from_date_of_birth": ""})

    page = AppTest.from_function(one_message, default_timeout=20).run()
    assert not page.exception
    assert "No record shown" in text_on(page) and "Rite Aid" not in text_on(page).split("No record shown")[1]


@pytest.mark.parametrize("run", RUNS, ids=lambda run: run["message_id"])
def test_only_pharmacy_messages_can_go_to_the_pharmacy(page, run):
    message_id, result = run["message_id"], run["decision"]["result"]
    page.button(key=f"open_{message_id}").click().run()
    buttons = {button.key: button for button in page.button}
    send = buttons.get(f"Send to pharmacy_{message_id}")
    if result != "pharmacy":
        assert send is None
        return
    assert send.disabled
    page.checkbox(key=f"verified_{message_id}").check().run()
    assert not page.button(key=f"Send to pharmacy_{message_id}").disabled


def test_the_page_cannot_call_the_ai():
    """Opens the page in a fresh Python and checks that the AI library and the key reader never load."""
    code = (
        "import sys; from streamlit.testing.v1 import AppTest; "
        "page = AppTest.from_file('app.py', default_timeout=20).run(); assert not page.exception; "
        "assert not {'anthropic', 'dotenv', 'refill_agent.reader'} & set(sys.modules)"
    )
    subprocess.run([sys.executable, "-c", code], cwd=PROJECT, check=True)


def test_saved_results_match_the_answers_and_hold_no_key():
    answers = read_csv(SETS["test"][1]) | read_csv(SETS["followup"][1])
    assert all(run["decision"]["result"] == answers[run["message_id"]]["result"] for run in RUNS)
    assert "sk-ant" not in json.dumps(RUNS)
    assert all("staff" not in (run["draft"]["reply"] or "").lower() for run in RUNS)
