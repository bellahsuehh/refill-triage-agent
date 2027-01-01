# Refill Triage Agent

An assistant that sorts medication refill messages for clinic staff.
Learning project. Plan: docs/PLAN.md. Rules: docs/RULES.md.

## Before any change
- Summarize what we will do next, ask 3 questions, and wait for a yes.
- Never change code or project files without that yes, even for small
  edits or steps in an approved plan.
- Ask before every commit or push.

## Project rules
- AI investigates and drafts. Code decides the route. People approve.
- docs/RULES.md is the source of truth. Don't invent or change rules.
- Use fake patients only. Never use real patient information.
- Never put API keys in chat, code, or GitHub.
- Keep all keys and other secrets in a `.env` file that is never uploaded
  to GitHub.
- Report real test results, including mistakes.
