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
    return " ".join(html.unescape(getattr(part, "value", None) or part.proto.body) for part in parts)


def test_urgent_is_first_and_has_no_draft(page):
    assert "Call this patient now" in text_on(page)
    assert len(page.text_area) == 0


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


def test_accept_needs_a_verified_patient(page):
    page.button(key="open_T035").click().run()
    assert page.button(key="Accept_T035").disabled
    page.checkbox(key="verified_T035").check().run()
    page.button(key="Accept_T035").click().run()
    assert "You chose: Accept" in text_on(page)


def test_the_record_shows_history_and_pharmacy(page):
    page.button(key="open_T035").click().run()
    shown = text_on(page)
    for detail in ["Rite Aid, 5th St", "Jul 28, 2026", "Amlodipine 5 mg", "Losartan 50 mg", "Nov 17, 2026: Losartan"]:
        assert detail in shown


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
    send = buttons.get(f"Send to the pharmacy_{message_id}")
    if result == "urgent":
        assert send is None
        return
    assert send.disabled
    page.checkbox(key=f"verified_{message_id}").check().run()
    assert page.button(key=f"Send to the pharmacy_{message_id}").disabled == (result != "pharmacy")


def test_the_page_cannot_call_the_ai():
    """Opens the page in a fresh Python and checks that the AI library and the key reader never load."""
    code = (
        "import sys; from streamlit.testing.v1 import AppTest; "
        "page = AppTest.from_file('app.py', default_timeout=20).run(); assert not page.exception; "
        "assert not {'anthropic', 'dotenv', 'refill_agent.reader'} & set(sys.modules)"
    )
    subprocess.run([sys.executable, "-c", code], cwd=PROJECT, check=True)


def test_saved_results_match_the_answers_and_hold_no_key():
    answers = read_csv(SETS["test"][1])
    assert all(run["decision"]["result"] == answers[run["message_id"]]["result"] for run in RUNS)
    assert "sk-ant" not in json.dumps(RUNS)
    assert all("staff" not in (run["draft"]["reply"] or "").lower() for run in RUNS)
