# Refill Triage Agent

An assistant for clinic staff that reads messy medication refill messages, checks them against written rules, and prepares each one for a person to approve.

**Status: in progress.** The rule checks work and are tested on 20 practice messages. The AI part is not built yet, so a person wrote down what each practice message says.

**AI investigates and drafts. Code decides the route. People approve.**

- [Plan](docs/PLAN.md): how refills work today, the goals, and the five stages
- [Rules](docs/RULES.md): how each message is sorted
- [Rule code](refill_agent/rules.py) and its [tests](tests/test_rules.py)

To run the tests, install [uv](https://docs.astral.sh/uv/), then run `uv run pytest`.

> This is a learning project. It uses only fake patients, its rules are made up for the demo, and it is not for real medical use. Never put real patient information in it.
