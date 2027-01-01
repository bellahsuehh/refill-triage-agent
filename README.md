# Refill Triage Agent

An assistant for clinic staff that reads messy medication refill messages, checks them against written rules, and prepares each one for a person to approve.

**Status: in progress.** Claude reads each message and chooses its own lookups, then code applies the rules. Code double-checks the AI's facts, and the AI drafts a reply for staff to edit. It has been tested on 100 new messages. Still to come: a review page.

**AI investigates and drafts. Code decides the route. People approve.**

- [Plan](docs/PLAN.md): how refills work today, the goals, and the five stages
- [Rules](docs/RULES.md): how each message is sorted
- [Agent](refill_agent/agent.py), its [lookups](refill_agent/tools.py), and the [rule code](refill_agent/rules.py), with [tests](tests)

## Test results

One run of each model on the same 100 new messages. The project owner checked the answers, and they were locked before any AI saw the messages.

| | Opus 5.6 | Sonnet 5.6 | Haiku 5.5 |
|---|---|---|---|
| Sent to the right place | 99 of 100 | 99 of 100 | 91 of 100 |
| Exactly the expected reasons | 98 of 100 | 98 of 100 | 88 of 100 |
| Urgent messages caught | 12 of 12 | 12 of 12 | 12 of 12 |
| Urgent or review messages marked routine or pharmacy | 0 | 0 | 0 |
| Cost for 100 messages | $1.81 | $0.91 | $0.05 |
| Average time per message | 3.3 seconds | 3.0 seconds | 3.3 seconds |
| Every result | [CSV](evals/results/test_opus.csv) | [CSV](evals/results/test_sonnet.csv) | [CSV](evals/results/test_haiku.csv) |

Cost and time leave out draft replies, which were not scored.

**Messages sent to the wrong place**
- **All three models (T018):** "I need both of my blood pressure medicines renewed." Opus and Sonnet named the right two medicines, but our double-check wrongly called that a guess. This was a bug in our code. We fixed it after the test, and the scores above were not changed.
- **Haiku, brand names (T012, T025, T033):** it didn't look up Flomax, Proscar or Singulair, so they seemed to be missing from the record.
- **Haiku, "out of refills" (T006, T009):** it read this as being out of medicine.
- **Haiku, earlier requests (T017, T021):** it looked up the past request but still didn't name the medicine.
- **Haiku, a question (T002):** it read a question about getting a medicine as a request to change one.

Every one of these mistakes sent the message to a person for review or a question, not past them.

**Our choice:** the agent now uses Sonnet 5.6. It scored the same as Opus 5.6 for half the cost.

**What these scores don't show**
- All the messages are made up. An AI that helped build this project wrote 96 of them, and the project owner wrote 4, so real messages may be harder.
- Each model ran once. Another run could score a little differently.
- There were only 12 urgent messages. Catching all 12 does not prove it would catch every emergency.

Earlier practice runs are in [data](data/practice_answers.csv) and [evals](evals). Those 20 messages were used to improve the agent, so they are not a fair score.

## Known limitations

- **Messages from family members** aren't handled yet. The agent assumes the patient wrote the message.
- All patients and messages are made up, and nothing has been tested in a clinic.

## Run the tests

To run the tests, install [uv](https://docs.astral.sh/uv/), then run `uv run pytest`. They use pretend AI replies, so they are free and need no API key.

> This is a learning project. It uses only fake patients, its rules are made up for the demo, and it is not for real medical use. Never put real patient information in it.
