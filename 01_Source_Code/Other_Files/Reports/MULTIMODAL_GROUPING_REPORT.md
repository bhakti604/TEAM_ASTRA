# Grouping reports of the same incident

**Date:** 31 December 2026. Local work only; nothing is deployed.

## Result

Two citizens can describe one incident in different words, languages and photos, and the reports now meet in one group. Each keeps its own number, photos and tracking. Clear cases are grouped automatically, unclear ones go to an officer, and contradictions keep reports apart.

**Pictures are not understood on this computer.** That needs a Gemini key. Without one the app says so on the officer's screen and uses text, place and time. What works locally is telling identical, edited and different photos apart.

## Before, and why

| Before | Cause |
|---|---|
| "Bin overflows" and "road covered with trash" could stay apart | Only complaints of one category were compared |
| Two dustbins at different landmarks in one town could be joined | Only the village was compared, not the landmark |
| The officer saw a score, not a reason | Reasons were not stored |
| Every report of one incident got its own work order | The action step did not look at groups |

## How the decision is made

`backend/app/services/similarity.py` compares two reports.

1. **Contradictions first.** Another taluka, village, landmark, gate or ward number, "another dustbin", or a different subject means separate. No score can outvote this.
2. **Weighted factors.** Place 30%, meaning 20%, cause 20%, time 10%, category and object 10%, photos 10%. These are the weights from the brief and can be changed in `config.py`. A factor nobody knows is left out, not guessed.
3. **The level.**

| Level | Condition | What happens |
|---|---|---|
| High | Exact place known on both sides, same cause, 0.72 or more | Grouped; an officer confirms or splits |
| Medium | 0.50 or more, but something is unknown | Only suggested to an officer |
| Low | Anything else | Kept separate |

A new report must fit every report already in the group. Private, confidential and anonymous complaints are never grouped automatically, and an officer of an ordinary case is never told that a private one is near.

Photos can support a group but never speak against one: two people stand in two places. No faces are recognised.

## The main example

| | Citizen A | Citizen B |
|---|---|---|
| Text | The dustbin near Mahur bus stand is overflowing. | The road near Mahur bus stand is covered with trash because the nearby dustbin is overflowing. |
| Photo | The bin | The road |

**Group:** Overflowing public dustbin causing garbage accumulation in the surrounding area near Mahur bus stand.
**Work:** Empty the overflowing dustbin · Remove the scattered garbage · Check that the place is clean
**Reason shown:** both are near the bus stand in Mahur, both concern the public dustbin, they describe garbage spreading from an overflowing bin, and they were reported within a few minutes.

| Other cases | Result |
|---|---|
| Bin at the bus stand, bin at the government hospital | Separate |
| Garbage and water leak at the same bus stand | Separate |
| Same bin again after the repair | New incident, linked to the earlier one |
| Same place without an exact landmark | Suggested to an officer |
| Harassment and garbage at the same place | Separate, and neither is mentioned to the other |

## For officers (Groups page)

- Common description, department, first and latest report, number of different citizens, cause, work, reason and review state.
- Photos side by side, with "same", "edited copy" or "different".
- Possible groups: **Group complaints**, **Keep separate**, **Mark as related**, **Request additional information**.
- Officers can add work nobody mentioned. "Resolve all" stays closed until every piece of work is ticked, and the server checks this too.
- One open work order per incident and department. When it is finished, the other reports stay open and an alert asks an officer to check them.
- Every decision is in the audit log. A pair that an officer kept apart is not suggested again.

## For citizens

> A similar problem has already been reported in this area. You can add your information or submit your own report.
>
> *Add supporting information · Submit my report · This is a different problem · Edit location*

Added information goes to the officer, and the citizen follows the progress under "My complaints" without seeing the other person's number, words or photos. "This is a different problem" is respected: such a report is not grouped automatically.

## Database

Additions only; existing rows are unchanged.

| Table | New |
|---|---|
| `incidents` | description, root_cause, actions, explanation, recurs_from |
| `photos` | scene (what an image model saw; empty here) |
| `case_relations` | officers' decisions about pairs, and recurrences |
| `supports` | information added by another citizen |

## Tests

- `backend/tests/test_grouping.py`: all scenarios above, officer decisions, shared work order, added information
- `e2e/test_improvements.py`: two citizens with different photos and an officer whose page updates by itself; an unclear pair; added information
- Whole project: 1,047 backend tests and 98 browser tests passed (final code, browser suite in one run)

| Offline measurement | Pairs | Wrong merges | Missed | Precision | Recall | Unclear pairs sent to an officer |
|---|---|---|---|---|---|---|
| First set, first run | 21 of 26 (5 not filed by the test script) | 0 | 2 | 1.00 | 0.82 | 2 of 2 |
| First set, after corrections | 25 | 0 | 1 | 1.00 | 0.92 | 3 of 3 |
| **New pairs, never used for tuning** | **10** | **0** | **1** | **1.00** | **0.80** | **1 of 1** |

The missed pairs were not lost: they were suggested to an officer. These are small invented sets, so treat the figures as a check and not as a field result. **Live Gemini and image understanding: not measured** (no key).

## Limits

- Image understanding is written (`services/scene.py`, a fixed list of allowed words) but was never run with a real model. Before it is switched on, note that faces in ordinary complaint photos are not blurred before they are sent.
- A landmark without a name ("near the school") is not enough for automatic grouping, because a town has many schools.
- Reports are compared for 72 hours. After a repair, 180 days of history are searched.
- Followed problems refresh every 15 seconds while the list is open.
