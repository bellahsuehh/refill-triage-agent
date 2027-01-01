# Refill Triage Agent

An assistant for clinic staff that reads messy medication refill messages, checks them against written rules, and prepares each one for a person to approve.

**Status: in progress.** Claude reads each message and code applies the rules. Still to come: letting the AI choose its own lookups, drafting replies, and a test on 100 new messages.

**AI investigates and drafts. Code decides the route. People approve.**

- [Plan](docs/PLAN.md): how refills work today, the goals, and the five stages
- [Rules](docs/RULES.md): how each message is sorted
- [Message reader](refill_agent/reader.py) and [rule code](refill_agent/rules.py), with [tests](tests)

## Practice results so far

One run on the 20 practice messages, using Claude Opus 5.6:

| | Score |
|---|---|
| Sent to the right place | 20 of 20 |
| Exactly the expected reasons | 17 of 20 |
| Average cost | Less than 1 cent per message |

**This is not a fair test of accuracy.** The AI's instructions were written by someone who had already seen these messages, and some of the examples in them are similar. The real test will use 100 new messages.

The three with different reasons ([all results](evals/practice_results.csv)):
- **M05:** the patient wrote "Xanax" and the record says "alprazolam." The AI can't look up brand names yet, so the message reached review as "not on the active list" instead of "controlled drug."
- **M16:** the AI also counted "cant sleep" as a symptom. The message was still urgent.
- **M18:** the AI also counted "my numbers are still high" as a symptom. The message still went to review.

## Run the tests

To run the tests, install [uv](https://docs.astral.sh/uv/), then run `uv run pytest`. They use pretend AI replies, so they are free and need no API key.

> This is a learning project. It uses only fake patients, its rules are made up for the demo, and it is not for real medical use. Never put real patient information in it.
