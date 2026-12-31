# Several problems in one message

**Date:** 31 December 2026. Local work only; nothing is deployed.

## Result

A citizen can describe several problems in one text or voice message. PRATISAAD now decides whether they are one complaint, one incident for several departments, several observations of one problem, or separate complaints. If it cannot tell, it asks. A personal safety matter is always split off from an ordinary one, and nothing stored for officers shows that the two came together.

## Before, and why

| Before | Cause |
|---|---|
| Every message became one complaint with one department | The intake read one main subject and ignored the rest |
| "Dustbin and harassment" became one private case, so the bin waited for the women's cell | Privacy was decided for the whole message |
| "Bin overflows and the road is full of garbage" could suggest road repair | The word "road" was read as a road problem |

## How it works now

1. `backend/app/services/issue_decomposition.py` cuts the message into statements, finds the subject and the place of each, and looks at how they are connected: a stated cause, the same subject, the same spot, or nothing.
2. A word like "and" or "also" never decides alone. "Near the broken road and the hanging wire" stays the description of one place.
3. Each issue is checked against the active policy for its department and privacy.
4. With a Gemini key, the model proposes a split too. Its answer is used only if every part consists of the citizen's own words. A message with a private matter is split by the local rules only and is not sent to the model for this.
5. The citizen chooses. Each chosen part becomes its own draft, is completed on its own and is confirmed on its own.

| Relationship | Example | Result |
|---|---|---|
| `single` | Garbage is not collected | One complaint |
| `same_problem` | The bin overflows, so the road is full of garbage | One complaint, three tasks: empty the bin, remove the garbage, check the place |
| `one_incident` | A burst pipe damaged the road and exposed a cable | One complaint, linked tasks for D002, D005 and D001. The road waits for the other two |
| `independent` | Streetlight is off, and no water supply | Two complaints |
| `mixed` | Dustbin overflows, and a woman is harassed | Two complaints, one private |
| `unclear` | Water leaks and the road is damaged | The citizen is asked whether it is one incident |

## Sample conversation

> **Citizen:** In Mahur a dustbin is overflowing, and a woman is also being harassed.
>
> **PRATISAAD:** If anyone is hurt or in danger, call 112 now. Do not wait for this complaint.
>
> I understand that you are reporting two different concerns in Mahur. 1. A personal safety concern. 2. The garbage bin is overflowing. These concerns need different departments. The private concern will be handled separately and confidentially. Would you like to continue with both complaints?
>
> *Continue with both · Continue with the private concern · Only: The garbage bin is overflowing · Keep it together as one private report · Edit details · Cancel*

"Leave quickly" is on the screen from this question on. The next question is whether anyone is in immediate danger. The reporter is not taken to be the victim, and no name, phone number or address is asked for.

| Part | Department | Privacy | Review |
|---|---|---|---|
| Overflowing dustbin | D003 Sanitation | Normal | By the ordinary rules |
| Safety concern | D017 District Women Support Cell | Confidential | Always a person |

## Keeping the two parts apart

- Each part has its own draft, trace, complaint number, deadline, evidence and timeline.
- The ordinary part is written only from its own words. If a word about the other matter could remain, a standard sentence is used instead.
- There is no parent record and no stored link, also not in the logs. Only the citizen's own screen shows that a second part follows.
- In an anonymous report every further part gets its own private code. The first code does not open the second report.
- The browser test records everything a sanitation officer's browser receives, live messages included. Neither the private number nor any word of the private matter was in it. Only the public lists of departments and categories are left out of that check, because they name the women's cell for everybody.

## Database

No table was changed for this part. Tasks use the existing Extension 3 tables.

## Tests

- `backend/tests/test_multi_issue.py`: 41 tests. The Gemini step was tested only with a stand-in model: failed, invented and manipulated answers change nothing
- `e2e/test_improvements.py`: the garbage and harassment case with a citizen and an officer at the same time, and the anonymous case with two codes
- Whole project: 1,047 backend tests and 98 browser tests passed (final code, browser suite in one run)

### Measurement with the offline rules

`python -m eval.scenario_eval` in `backend`, on invented messages in English, Marathi, Hindi and Roman script.

| | Relationship right | Departments right | Private words in the ordinary part |
|---|---|---|---|
| First set, first run | 26 of 30 | 21 of 23 | 0 |
| First set, after correcting what it showed | 29 of 30 | 23 of 23 | 0 |
| **New messages, never used for tuning** | **9 of 12** | **6 of 9** | **0** |

The last row is the first run on that set and is the honest estimate for new wording. Afterwards three gaps it showed were corrected: a teacher touching children is now seen as a child safety matter, "trash is piling up" as a garbage problem, and "the power keeps going" as a power cut. Since then the set gives 11 of 12 and 8 of 9, which is no longer an unseen result.

**Live Gemini: not measured.** No key is set on this computer.

The assistant answered a message in about 49 ms (typical) and 57 ms (slowest 5%), measured on the server without network time.

## Limits

- The offline rules know common wording. An unusual sentence can stay one complaint; an officer can still create tasks for other departments.
- "Water leaks and the road is damaged" is asked, not guessed.
- The official category list has no category for ordinary power cuts, only for streetlights and dangerous wires. Such a complaint is split off correctly and then goes to a person at the district office, not directly to D005.
- At most four separate complaints are made from one message.
- A voice message goes through the same steps after it becomes text. Real speech was not tested here.
