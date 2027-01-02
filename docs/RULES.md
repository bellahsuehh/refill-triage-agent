# Refill rules (draft 5)

> **Made-up rules for a demo, not medical guidance.** A urology nurse gave feedback on seven sample messages, but no clinician has approved these rules. All patients in this project are fake.

These rules decide where each refill message goes. The AI only reads the message. Code applies these rules. A person makes the final decision.

## Words used here

- **Refill:** the prescription still has refills left, so the pharmacy can usually fill it.
- **Renewal:** no refills are left, or the prescription expired, so the clinic must authorize more.
- **Controlled drug:** a drug with stricter legal limits because it can be misused. Schedule II is the tightest group that can be prescribed.
- **Days left:** how much medicine the patient should still have.
  `days left = days supplied - days since last fill` (never below 0)

## The five results

Each medicine gets its own result. Check every rule. If more than one result applies to a medicine, use the one highest on this list, but show all the reasons.

| Order | Result | Meaning |
|---|---|---|
| 1 | **Urgent** | Possible emergency. Staff see it first. |
| 2 | **Needs clinician review** | A clinician must look before anything happens. |
| 3 | **Needs more info** | We can't tell who, which drug, or which dose. |
| 4 | **Routine renewal** | It needs a renewal and every check passed. A clinician still approves it, but no in-depth review is needed. |
| 5 | **Pharmacy can handle it** | Valid refills remain. |

## When a message asks for more than one medicine

- **Each medicine gets its own result.** One can go to the pharmacy while another needs a renewal.
- **The message stays one item in the staff list,** placed by its most serious result. Staff see a line for each medicine.
- **Some problems hold every medicine in the message,** because they are about the patient or the whole message:
  - an emergency symptom (U1) or any other symptom (C1)
  - an overdue appointment (C4), or an appointment date missing from the record (C9)
  - an unclear patient (M1)
  - a message the system couldn't read reliably (C9)
- **Every other problem affects only its own medicine,** such as a controlled drug, asking too early, or already being out.

## The rules

### Urgent

| Rule | When it applies |
|---|---|
| **U1** Emergency symptom | The message mentions chest pain, trouble breathing, fainting, a severe allergic reaction, thoughts of self-harm, new confusion, or being unable to urinate at all. Trouble starting or a weak stream is C1, not U1 |

### Needs clinician review

| Rule | When it applies |
|---|---|
| **C1** Other symptom | Any symptom or side effect that is not in U1, such as dizziness or trouble sleeping |
| **C2** Controlled drug | The drug is a controlled drug, whatever the refill count |
| **C3** Too early, needs a renewal | More than **7** days left, and no valid refills remain |
| **C4** Overdue appointment | The last appointment was more than **12 months** ago |
| **C5** Overdue lab | The drug needs a lab test, and it is missing or too old |
| **C6** Already out | The patient says they are out, or 0 days are left, even if refills remain. Mark as **high priority** |
| **C7** Not on the active list | The drug or dose is clear, but it isn't an active prescription for this patient |
| **C8** Change requested | The patient wants a different dose or drug |
| **C9** System problem | The AI failed, reached its limit of 6 lookups, still had a mismatch after one retry, or the patient's record is missing something a rule needs |
| **C10** Not working | The patient says the medicine isn't working, or that their numbers are still high. A high reading is not counted as a symptom |
| **C11** Stopped taking it | The patient says they stopped taking the medicine, even if refills remain. Running out is C6, and missing a dose or two doesn't count |

**What staff do first for symptoms and stopped medicines**

| What the patient says | Suggested next step |
|---|---|
| Any symptom that is not an emergency (C1) | Call the patient to triage, then send to a clinician |
| Stopped because of symptoms (C11) | Call the patient to triage, then send to a clinician |
| Stopped because they forgot or chose to (C11) | The nurse checks if it's okay to restart |
| Stopped, but the reason is missing or is something else (C11) | The nurse asks why they stopped |

The AI reports the reason and the patient's exact words. Code picks the next step. A clinician still approves any renewal.

### Needs more info

| Rule | When it applies |
|---|---|
| **M1** Patient unclear | The full name and date of birth don't both match exactly one patient, or one is missing |
| **M2** Drug unclear | No drug is named, or it could mean more than one of their prescriptions |

### Routine renewal

| Rule | When it applies |
|---|---|
| **R1** Everything passed | It needs a renewal, and nothing above applies |

### Pharmacy can handle it

| Rule | When it applies |
|---|---|
| **P1** Refills remain | At least 1 refill is left, the prescription hasn't expired, and nothing above applies. If more than 7 days are left, tell staff it is early: insurance may not pay yet |

## Details that are easy to miss

- **Exact cut-offs:** 7 days left is fine; 8 is too early. An appointment exactly 12 months ago is fine; one day more is overdue.
- **0 refills left is normal.** It means a renewal, not a rejection.
- **Emergency symptoms still count** when we don't know who the patient is, or when the AI fails.
- **Emergency words are checked twice.** Code also searches the message for words like "chest" or "can't breathe." If it finds one, the message is urgent (U1), even if the AI missed it. This can cause false alarms, such as "no chest pain."
- **Never guess.** If a drug could match two prescriptions, ask.
- **Pharmacy not mentioned:** use the one on file and show it to staff.
- **Cautious choices:** some rules are stricter than real life may be. C2 sends every controlled drug to a clinician, even though federal law allows refills on Schedule III and IV drugs. C4 and C6 also send patients to a clinician when valid refills remain. Real clinics may send these patients straight to the pharmacy, so our results may differ from theirs.

## Draft replies

- **Urgent messages get no draft.** Staff see "Call this patient now."
- **Drafts never include anything from the patient's record,** such as a medicine or pharmacy the patient didn't mention. A matching name and birth date is not proof of who sent the message. Staff see those details separately and verify the patient first.
- **Drafts never give medical advice** or promise a refill, an approval or a time.
- **Replies to messages that need review never sound like a yes.** They say the request was received and the care team needs to review it. If the patient asked to switch, the reply says "your request to change your medicine."
- **For a symptom that isn't an emergency,** the reply says someone will call, using the number on file, without showing the number or repeating the symptom. If there is no number on file, it asks for one. Staff should only send it if they are going to call.
- **Staff check and edit every draft.** The system never sends anything.

## Examples

Unless stated otherwise, the patient was seen recently, has 0 refills left and has 5 days of medicine left.

| Message | Result | Why |
|---|---|---|
| "almost out of my lisinopril, can u send to the CVS on Main" | Routine renewal | R1 |
| Same message, but 2 refills remain | Pharmacy can handle it | P1 |
| "need my lisinopril, also been really dizzy" | Needs clinician review | C1 |
| "refill my lisinopril, having chest pain today" | Urgent | U1, C1 does not apply |
| "need my blood pressure pill" (they take two) | Needs more info | M2 |
| "refill lisinopril", 40 days left, 0 refills | Needs clinician review | C3 |
| "refill lisinopril", 40 days left, 2 refills remain | Pharmacy can handle it | P1, marked early |
| "I ran out of lisinopril yesterday", 2 refills remain | Needs clinician review, high priority | C6 |
| "need more lisinopril but it isn't working" | Needs clinician review | C10 |
| "need my lisinopril, I stopped a few weeks ago", 2 refills remain | Needs clinician review | C11, the nurse asks why |
| "need my losartan and my levothyroxine", 2 levothyroxine refills remain | Losartan: routine renewal. Levothyroxine: pharmacy can handle it. Listed under routine renewal | R1, P1 |

## Decisions and reasons

| # | Question | Decision | Why |
|---|---|---|---|
| 1 | How many days left is too early? | More than 7 | A simple cut-off for the demo. Real limits vary by insurer |
| 2 | How long since an appointment is too long? | More than 12 months | One real protocol requires a visit within the past year |
| 3 | Which symptoms are emergencies? | The seven in U1 | Chosen for the demo; they could be life-threatening or need care right away. Being unable to urinate and new confusion were added by the project owner, who has worked in a urology clinic |
| 4 | Do all controlled drugs go to a clinician? | Yes | Both real protocols keep them out of routine nurse refills |
| 5 | Out of medicine, refills remain? | Clinician, high priority | They may have missed doses. This is a cautious judgment call; no source covered this exact case |
| 6 | Too early, refills remain? | Pharmacy | The clinic has nothing to authorize. The pharmacy and insurer usually handle the timing |
| 7 | Two medicines with different results? | Each gets its own result; the message is listed by the most serious | A needed renewal is not hidden behind the other medicine's refills |
| 8 | The patient stopped taking the medicine? | A person looks first, even if refills remain | A urology nurse said the reason matters: a nurse can handle it if they forgot or chose to stop, but symptoms mean talking to a clinician |
| 9 | What happens first with a symptom that isn't an emergency? | Call the patient to triage | The same nurse said this about burning when urinating. Using it for every symptom was the project owner's choice |

## Research behind the rules

These shaped the demo rules. They do not make the rules medically approved.

- [San Francisco Health Network nurse refill protocol](https://www.sfdph.org/dph/hc/JCC/SFGH/Agendas/2019/August%2027/Creds__12%20SFHN%20RN%20Med%20Refill%20Protocol%20070819_Credentials.pdf) (2019 draft with edits). Excludes controlled drugs, possible side effects, and overuse or underuse: supports C1, C2 and C6.
- [Prescription Request Protocol, shared by Migrant Clinicians Network](https://migrantclinician.org/file/240475/download). Sends controlled drugs, dose changes and "medication not effective" to the practitioner, and requires a visit within a year: supports C2, C4, C8 and C10.
- Insurers often won't pay until about [75%](https://www.goodrx.com/blog/problems-filling-prescriptions-what-to-do/) to [85%](https://ldh.la.gov/assets/docs/BayouHealth/Pharmacy/PharmFacts/Pharmacy_Facts_1.12.24.pdf) of the last supply is used (from search summaries): supports decision 6.

## Legal background

- Schedule II prescriptions cannot be refilled ([21 CFR 1306.12](https://www.law.cornell.edu/cfr/text/21/1306.12)).
- Schedule III and IV prescriptions allow at most five refills, within six months of the date issued ([21 CFR 1306.22](https://www.law.cornell.edu/cfr/text/21/1306.22)).

State laws and clinic policies can be stricter. This demo does not cover them.
