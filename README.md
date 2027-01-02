# Refill Triage Agent

An assistant for clinic staff that reads messy medication refill messages, checks them against written rules, and prepares each one for a person to approve.

**AI investigates and drafts. Code decides the route. People approve.**

**[Try the live demo](https://refill-triage-agent.streamlit.app)** (made-up patients, free, nothing to install; it may take a moment to wake up)

![The review page. Messages are grouped by result, and the chosen message shows its reasons, the patient record, a draft reply and the suggested next steps.](docs/review-page.jpg)

## How it works

![Diagram. The AI investigates a message with up to 6 lookups. Code double-checks the answer and can send it back one time. If it is still wrong, a clinician looks. Otherwise code decides the group, the AI drafts a reply unless it is urgent, and a person verifies and approves.](docs/how-it-works.svg)

1. **Investigate:** Claude reads the message and chooses its own read-only lookups, such as the patient's prescriptions.
2. **Double-check:** code checks the AI's facts against the message and the record, and looks for emergency words.
3. **Decide:** code applies the written rules and picks one of five results: urgent, needs review, needs more info, routine renewal or pharmacy.
4. **Draft:** Claude writes a reply for staff to edit. Urgent messages get no draft, because staff should call.
5. **Approve:** a person makes the final decision. Nothing is sent automatically.

On 100 made-up test messages, it sent 99 to the right place and caught all 12 urgent ones. That was before a nurse's feedback led to [one more rule](#what-changed-after-a-nurses-feedback). [See the results and every mistake](#test-results).

- [Plan](docs/PLAN.md): how refills work today, the goals, and the five stages
- [Rules](docs/RULES.md): how each message is sorted
- [Agent](refill_agent/agent.py), its [lookups](refill_agent/tools.py), and the [rule code](refill_agent/rules.py), with [tests](tests)

## Why I built it this way

**The problem.** Patients write things like "refill my blood pressure med." Staff then have to work out which medicine they mean, check the record, and notice whether anything in the message is urgent. I wanted to speed up that sorting without taking the decision away from people.

**What makes it an agent.** The AI chooses its own next step. It reads the message, decides what to look up, reads what it finds, and decides whether it needs more. Different messages take different paths:

| Message | What the AI chose to look up |
|---|---|
| "ran out of my oxybutynin two days ago" | Nothing, because the medicine is named |
| "refill my blood pressure med" | The patient's prescriptions |
| "can you refill the same one i asked for last month?" | Past requests, then prescriptions |

It has limited freedom on purpose. It can only read records. It can't change them, approve a refill or send a message.

**Why there are two loops**
- **The lookup loop** is there because one look isn't always enough. It stops at 6 lookups or about 5 cents per message, so a confusing message can't run up time and cost. Either way, a person takes over.
- **The check loop** is there because AI can sound sure and still be wrong. Code compares its answer with the message and the record. If something doesn't match, the AI is told what was wrong and gets one more try. After that, the message goes to a person, because guessing again isn't safer.

**Why some parts are AI and some are code**

| Part | Who | Why |
|---|---|---|
| Understanding the message | AI | People misspell, ramble and describe a medicine without naming it. Fixed rules can't cover every way to say it. |
| Checking the AI | Code | The AI shouldn't grade its own work. |
| Looking for emergency words | AI and code | If one misses an emergency, the other may still catch it. Either one is enough to mark a message urgent. |
| Choosing the group | Code | The same facts should always get the same answer, and staff should be able to see which rule was used. |
| Drafting a reply | AI | Each message needs its own wording. Code looks for wording that promises a refill or gives medical advice, and staff check every draft. |
| Approving | Person | A mistake could hurt someone, so a person has the final say. |

**Why Sonnet.** I started with Opus, the larger model, then gave three models the same 100 messages. Sonnet sent as many to the right place as Opus (99) for half the cost. Haiku was much cheaper, but it got 9 wrong. None of those skipped a person, but each would give staff extra work. At about a penny per message, I chose the accuracy.

**Why it is cautious.** Sending a simple request to a clinician costs a few minutes. Missing an emergency could cost much more. So when more than one rule applies, the most serious one wins, and when the system fails, the message goes to a person.

**Why the answers were locked first.** I checked the correct answer for all 100 messages before any AI saw them, so the results couldn't change what counted as right.

## What changed after a nurse's feedback

I tried a long, messy message from a patient who had stopped taking their medicine because of headaches. The agent sent it to a clinician, but never told staff that the patient had stopped. I then showed a urology nurse seven made-up messages and asked how their clinic would handle them.

- **Five matched** what the agent already did.
- **Burning when urinating:** the nurse would call the patient to triage first. The page now suggests that for every symptom that isn't an emergency. Using it for all of them was my choice.
- **Stopped taking a medicine:** the nurse said it depends on why. That became a new rule, C11. If they forgot or chose to stop, a nurse looks first. If symptoms made them stop, staff call the patient and a clinician looks.

I then ran 10 new messages, with the answers written first. All 10 went to the right place for the right reasons ([messages](evals/followup_messages.csv), [answers](evals/followup_answers.csv), [results](evals/results/followup_sonnet.csv)). Without the new rule, two of those patients would have gone straight to the pharmacy and two would have been treated as routine renewals.

This is a small check, not proof. AI wrote nine of the messages and all 10 answers, and the tenth is the message that showed the problem. One nurse's feedback is helpful, but it isn't clinical approval.

## Test results

These scores are from before rule C11 was added. The 100 messages have not been run again since.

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

**What these scores don't show**
- All the messages are made up. An AI that helped build this project wrote 96 of them, and the project owner wrote 4, so real messages may be harder.
- Each model ran once. Another run could score a little differently.
- There were only 12 urgent messages. Catching all 12 does not prove it would catch every emergency.

Earlier practice runs are in [data](data/practice_answers.csv) and [evals](evals). Those 20 messages were used to improve the agent, so they are not a fair score.

## How it compares with published guides

I chose these points from guides by Anthropic ([building agents](https://www.anthropic.com/engineering/building-effective-agents), [testing agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)) and OpenAI ([building agents](https://openai.com/business/guides-and-resources/a-practical-guide-to-building-ai-agents/)). This is my own review, not a certification.

| Guidance | From | Status |
|---|---|---|
| Use an agent only when simpler automation won't work | Both | ✅ Patients' messages are messy |
| Keep the design simple | Anthropic | ✅ One agent, four read-only tools |
| Show how it reached its answer | Anthropic | ✅ A reason for every result |
| Set stopping limits | Both | ✅ 6 lookups, one retry, about 5 cents per message before the draft reply |
| Use layers of safety checks | OpenAI | ✅ AI, code and a person |
| Keep a person in charge of risky actions | OpenAI | ✅ A person approves everything |
| Start with a strong model, then try cheaper ones | OpenAI | ✅ Compared three models |
| Start testing with 20 to 50 tasks | Anthropic | ✅ 100 messages |
| Run each test several times | Anthropic | ⬜ Not yet, each model ran once |
| Test with real users | OpenAI | ⬜ Not yet, one nurse gave feedback |

## Known limitations

- **Messages from family members** aren't handled yet. The agent assumes the patient wrote the message.
- All patients and messages are made up, and nothing has been tested in a clinic.

## Try it

Install [uv](https://docs.astral.sh/uv/), download this project, and open a terminal in its folder.

**Open the review page on your computer.** It shows saved results, so it is free and needs no API key.

```bash
uv run streamlit run app.py
```

**Run the tests.** They use pretend AI replies, so they are also free and need no API key.

```bash
uv run pytest
```

**Run the agent on a practice message.** This calls Claude and costs about 1 cent. First copy `.env.example` to `.env` and add your own API key. Never upload `.env`.

```bash
uv run python -m refill_agent.triage M04
```

Built by a former medical assistant in urology, with help from Claude Code.

> This is a learning project. It uses only fake patients, its rules are made up for the demo, and it is not for real medical use. Never put real patient information in it.
