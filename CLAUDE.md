# Refill Triage Agent

An assistant that sorts medication refill messages for clinic staff.
Learning project. Plan: docs/PLAN.md. Rules: docs/RULES.md.

## Before any change
- Summarize what we will do next, ask 3 questions, and wait for a yes.
- Never change code or project files without that yes, even for small
  edits or steps in an approved plan.
- Ask before every commit or push.

## One chat edits at a time
- Before the first edit for each request, check whether another chat is
  working in this folder (list the sessions if you can), and run
  `git status` to look for changes this chat didn't make.
- If you find either one, stop. Warn the user in plain words, name the other
  chat or the changed files, and do not edit, commit or push.
- Do this even if the user already said yes to the edit. Continue only after
  the other chat is finished and the user confirms its changes are okay.
- If you can't check for other chats, say so and ask the user first.
- Reading files and answering questions is always fine.

## Project rules
- AI investigates and drafts. Code decides the route. People approve.
- docs/RULES.md is the source of truth. Don't invent or change rules.
- Use fake patients only. Never use real patient information.
- Never put API keys in chat, code, or GitHub.
- Keep all keys and other secrets in a `.env` file that is never uploaded
  to GitHub.
- Report real test results, including mistakes.

## Where things stand
- Finished and live: https://refill-triage-agent.streamlit.app
- 16 rules. C11 (stopped taking it) came from a nurse's feedback.
- The 99 of 100 score is from before C11. Always say so.
- It checks its own work. It does not learn by itself.

## Money
- Ask before every paid AI run and give the estimated cost.
- The public page must never call the AI or use the key.

## Checking changes
- Free tests: `uv run pytest`
- See the page: `uv run streamlit run app.py`
- Write test answers before the AI sees the messages.
- Never change old test results.
- Pushing to GitHub also updates the live demo.
