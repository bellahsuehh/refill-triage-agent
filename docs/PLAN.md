# Refill Triage Agent: overview and plan

## Context: why build this

Medication refill messages are often vague, and sorting them takes clinic staff time. This project tests whether an AI agent can help safely, using only made-up patients.

**The project in one sentence:** an assistant for clinic staff that reads messy refill messages, checks them against the clinic's rules, and prepares each one for a person to approve.

**Approving this plan starts Stage 1 only:** a folder and three documents, with no code and nothing on GitHub.

## How refills work today

**Two words that get mixed up**
- **Refill:** the prescription still has refills left. The patient can usually go straight to the pharmacy.
- **Renewal:** no refills are left, or the prescription expired. The clinic must authorize more.

Patients say "refill" for both. Clinics mostly deal with renewals, so "0 refills left" is a normal request, not an error.

**What typically happens at a clinic**

| Step | Who | Where it gets slow |
|---|---|---|
| 1. A patient or pharmacy sends a request | Patient, pharmacy | Vague: "need my BP pill" |
| 2. Find the patient's chart | Staff | Missing or unclear details |
| 3. Check the drug, last fill, last visit and labs | Staff or nurse | Looking in several places |
| 4. Compare with the clinic's written rules (a "protocol") | Nurse or trained staff | Easy to apply inconsistently |
| 5. Approve under the rules, or send to a clinician | Nurse or clinician | Waits in an inbox |
| 6. Send to the pharmacy and tell the patient | Staff | More messages and calls |

Clinics vary. This combines a federal (AHRQ) sample workflow, which predates electronic prescribing, with a 2023 clinic study.

**Evidence that it matters**
- The AMA estimates renewals can take over 300 hours of physician and staff time a year.
- In the 2023 study, a shared protocol plus a dedicated refill nurse significantly cut the typical completion time.

**This already exists commercially.** Health Catalyst's Embedded Refills checks requests against clinic rules inside the medical record. That shows the problem is real. Our focus is the messy *patient message* and openly published safety results. We should not claim to have invented refill automation.

## How the agent would help

| Today | With the agent |
|---|---|
| Staff interpret each message | AI investigates it and pulls out the drug, dose, pharmacy and symptoms |
| Staff look up each fact | AI chooses the lookups, and the facts appear on one screen |
| Rules are applied from memory or a document | Code applies the same rules every time and shows why |
| Urgent messages can sit in the queue | Possible urgent messages go to the top |
| Staff write replies from scratch | AI drafts a reply for staff to edit |
| **A person decides** | **A person still decides** |

### Example
> "hi its Maria, almost out of my lisinopril, can u send to the CVS on Main"

1. **AI investigates:** reads lisinopril, CVS on Main, almost out and no symptoms, then looks up Maria and her prescriptions.
2. **Code verifies:** the facts match her record: 0 refills left, 5 days of medicine left, seen 4 months ago.
3. **Code checks the rules:** all pass.
4. **Result:** *Routine renewal*, with the reasons and a draft reply.

If she added "and I've been really dizzy," it would go to a person for review instead.

### The five possible results
Each medicine gets its own result. If several apply to one medicine, the first one on this list wins. A message with two medicines is listed by its most serious result.

1. **Urgent:** possible emergency; staff see it first
2. **Needs clinician review:** symptoms, a controlled drug, already out, too early with no refills left, an overdue appointment or lab, or anything the system is unsure about
3. **Needs more info:** unclear patient, drug or dose
4. **Routine renewal:** no valid refills, and every check passed
5. **Pharmacy can handle it:** valid refills remain

## Goals

**Success means**
- **Zero** requests that needed review or urgent care marked "routine renewal" or "pharmacy can handle it" in the final test
- At least 90% of 100 new test messages get the correct result
- Every result shows its reasons, and every mistake is published
- You can explain every rule without help

These are targets. We report the real numbers even if we miss them. Zero mistakes in 100 fake messages would not prove it is safe for real patients.

**What it will not do**
- Use real patient information
- Approve, prescribe, send messages or contact a pharmacy
- Give medical advice or claim to be ready for a real clinic

## Design

**AI investigates and drafts. Code decides the route. People approve.**

Each message goes through five steps. Steps 2 to 4 follow the same idea as Nabil's claims agent.

| Step | What happens | Done by |
|---|---|---|
| 1. Investigate | Read the message and choose which lookups are needed | AI, using tools |
| 2. Verify | Confirm the patient match, confirm every fact came from the message or a lookup, and search the original message for emergency words | Code |
| 3. Check | Apply the rules in `docs/RULES.md` | Code |
| 4. Decide | Choose one of the five results for each medicine and list the reasons | Code |
| 5. Draft | Write a reply for staff to edit | AI |

Then a person reviews it.

**Why this is an agent.** A workflow follows the same steps every time. In step 1, the AI chooses its own next lookup based on what it finds. Steps 2 to 4 stay fixed in code because they decide safety.

**Tools the AI can choose from**

| Tool | Example use |
|---|---|
| Find patient | Match the sender to a record |
| See prescriptions | Work out what "my bp pill" means |
| Look up drug name | Learn that Xanax is alprazolam |
| See past requests | Understand "same as last time" |
| Ask for missing info | Draft a question for the patient, then stop |

**Limits**
- Tools can only look things up. The AI cannot approve, send, or change records or rules.
- After 6 tool uses without an answer, the message goes to a person.
- **One retry (our loop):** if Verify finds a mismatch, such as a drug that came from neither the message nor a lookup, the AI investigates once more. If it still doesn't match, the message goes to a person.

**Activity log.** For each message, save which tools the AI chose, the rules that applied, the result, the time and the cost. It contains fake data only and never the API key.

- If the AI fails or returns something invalid, the message goes to a person.
- A simple word check backs up the AI on urgent symptoms, so one AI miss is less likely to matter.
- The rule code never relies on the AI's opinion of its own confidence.

**Tools:** Python; `uv` (installs Python and add-ons, already on your Mac); Pydantic (checks that data has the right shape); pytest (runs tests); Claude API (the AI); Streamlit (simple web page).

**Web page:** it runs on your own Mac for free, so you don't need to buy a domain (a custom web address). The public version shows saved example results and never calls the AI, so visitors can't run up your bill. Live AI runs happen only on your Mac.

**Secrets:** the real API key goes in `.env`, which is never uploaded. `.env.example` is a blank template that shows others which key they need.

**Folder:** `refill-triage-agent`

```
README.md              front page
CLAUDE.md              instructions for Claude
.env.example           blank template for the API key
.gitignore             keeps .env off GitHub
docs/PLAN.md           this overview
docs/RULES.md          rules in plain English
data/                  fake patients and messages
examples/              5 messages with their output, one per result
refill_agent/          investigating, tools, rules, drafting, activity log
tests/                 checks on the code
evals/                 the 100-message test and results
app.py                 review screen
```

**References, for ideas only (no code copied)**
- `nabil-ettehadi/medical-claims-intake-agent`: measured results and a clear README
- `Karim-Bennia/Prescription-Refill-Agent`: rules kept in one small file (`agent/policy.ts`)
- `Kn1ght-10/Patient-Intake-Agent`: a manageable size

## Stages

| Stage | What we make | Move on when |
|---|---|---|
| 1. Rules and fake data | Rules document, then 15 patients and 20 practice messages | You can sort all 20 by hand |
| 2. Rule checks | Code and tests, no AI | Tests pass and you can explain each rule |
| 3. Add the AI | First simple message reading, then the tools, limits, retry, activity log and reply drafts | The 20 practice messages work and you can explain why the AI chose each tool |
| 4. Real test | 100 new messages, including urology patients, with answers you checked first | Every mistake is recorded and explained |
| 5. Publish | Review web page with saved results, README, demo, GitHub | A stranger understands it in minutes |

- I explain a short plan before each stage and ask before every commit (saved snapshot) or push (upload to GitHub).
- Urology messages are invented from general experience. Never copy a real patient's message or details.
- In Stage 3 you create the API key yourself, set a spending limit, and keep it out of chat and GitHub.

## What the README will include

- The problem, the design and the test results, including mistakes, time and cost per message
- **Why not AI for everything?** Rules with one clear answer, such as days left, use code because it gives the same answer every time. AI handles messy language and choosing lookups.
- Limitations: fake data only, and never tested in a clinic

## Later, not in version 1

- **Spot checks:** a person double-checks a few random "routine renewal" messages to catch mistakes nobody noticed.

## Stage 1: what happens after approval

1. Create the folder with `docs/PLAN.md`, `docs/RULES.md` and a short `README.md`.
2. You review the rules and make the choices below.
3. Only then do we create the fake patients and messages.

**Starting rules for you to change.** These are made-up examples for a demo, not medical guidance.

| Your choice | Suggested start |
|---|---|
| Too early | More than 7 days of medicine left. Pharmacy if refills remain, otherwise a clinician |
| Overdue appointment | Not seen in 12 months. Goes to a clinician, even if refills remain |
| Controlled drugs | Always go to a clinician |
| Urgent words | Chest pain, trouble breathing, fainting, severe allergic reaction, thoughts of self-harm |
| Any other symptom | Goes to a clinician |
| Already out of medicine | Goes to a clinician, marked high priority |

Two federal rules behind the controlled-drug choice: Schedule II prescriptions cannot be refilled. Schedule III and IV prescriptions allow at most five refills within six months.

## How we check it works

- **Stage 1:** you sort the 20 messages using only the rules; disagreements show us which rules are unclear.
- **Stage 2:** `uv run pytest` passes, including the exact cut-offs (such as 7 versus 8 days left).
- **Stage 3:** practice messages run from start to finish, including a forced AI failure, a failed retry and reaching the 6-tool limit, which must all go to a person.
- **Stage 4:** the 100 messages stay unused until the final run. If we fix the agent afterwards, we say so and use new messages for any new score.
- **Stage 5:** we open the review screen, approve and change a few requests, check that the public page never calls the AI, and check that no key is in the GitHub files.

## Sources

- [AHRQ sample refill workflow](https://digital.ahrq.gov/health-it-tools-and-resources/implementation-toolsets-e-prescribing/toolset-e-prescribing/tool-52b-sample-task-table-delegation)
- [2023 refill protocol study, PRiMER](https://journals.stfm.org/primer/2023/khan-2023-0036/)
- [AMA on renewal time](https://www.ama-assn.org/practice-management/sustainability/3-steps-cut-down-time-spent-rx-renewals)
- [Refills vs. renewals, Express Scripts](https://www.express-scripts.com/pharmacy/blog/refills-vs-renewals) (search summary only)
- [Health Catalyst Embedded Refills](https://healthcatalyst.com/products/embedded-refills)
- Federal rules: [21 CFR 1306.12](https://www.law.cornell.edu/cfr/text/21/1306.12), [21 CFR 1306.22](https://www.law.cornell.edu/cfr/text/21/1306.22)
