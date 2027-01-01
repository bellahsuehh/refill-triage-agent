# Refill Triage Agent

An assistant for clinic staff that reads messy medication refill messages, checks them against written rules, and prepares each one for a person to approve.

**Status: in progress.** Claude reads each message and chooses its own lookups, then code applies the rules. Code double-checks the AI's facts, and the AI drafts a reply for staff to edit. Still to come: a test on 100 new messages and a review page.

**AI investigates and drafts. Code decides the route. People approve.**

- [Plan](docs/PLAN.md): how refills work today, the goals, and the five stages
- [Rules](docs/RULES.md): how each message is sorted
- [Agent](refill_agent/agent.py), its [lookups](refill_agent/tools.py), and the [rule code](refill_agent/rules.py), with [tests](tests)

## Practice results so far

One run of each version on the same 20 practice messages, using Claude Opus 5.6:

| | Reading only | With lookups |
|---|---|---|
| Sent to the right place | 20 of 20 | 20 of 20 |
| Exactly the expected reasons | 17 of 20 | 20 of 20 |
| Average cost per message | 0.8 cents | 1.4 cents |
| All results | [CSV](evals/practice_results.csv) | [CSV](evals/practice_results_agent.csv) |

**This is not a fair test of accuracy.** The AI's instructions were written and improved using these same messages. The real test will use 100 new ones.

What changed for the three messages with different reasons:
- **M05:** a lookup fixed it. The AI now finds that "Xanax" is the alprazolam on the patient's record.
- **M16:** the expected answer changed. We decided that "cant sleep" does count as a symptom.
- **M18:** the instructions changed. We decided that a high reading means "not working," not a symptom.

The AI used a lookup for 6 of the 20 messages, and it was always "see prescriptions." The other three lookups have not been used in a full run yet.

## Known limitations

- **Messages from family members** aren't handled yet. The agent assumes the patient wrote the message.
- All patients and messages are made up, and nothing has been tested in a clinic.

## Run the tests

To run the tests, install [uv](https://docs.astral.sh/uv/), then run `uv run pytest`. They use pretend AI replies, so they are free and need no API key.

> This is a learning project. It uses only fake patients, its rules are made up for the demo, and it is not for real medical use. Never put real patient information in it.
