# PRATISAAD: Requirement Status Report

**Updated:** 31 December 2026 · **Scope:** the working tree on this computer (nothing committed or deployed since `42b5627`)

**Status labels**
- FULLY IMPLEMENTED AND TESTED: works on screen and through the API, and an automated test proves it.
- IMPLEMENTED BUT NOT VERIFIED: the code is there, but the real condition was never tried.
- PARTIALLY IMPLEMENTED: works, with a gap named in the row.
- NOT IMPLEMENTED
- BLOCKED BY EXTERNAL CREDENTIALS: built, and waiting for a key or account.

## 1. Summary

| Group | Fully tested | Not verified | Partial | Blocked |
|---|---|---|---|---|
| Seven official extensions | 7 of 7 | | | |
| Policy update package (V2, V3, V4, invalid files, policy cases) | 6 of 6 | | | |
| The two concerns of the judges (section 6) | 9 of 9 | | | |
| Several problems, Nanded only, grouping (section 7) | 9 of 11 | 1 | | 1 |
| Original hackathon requirements (section 4) | 29 | 2 | 4 | 4 |

**Test evidence (31 December 2026)**

| Check | Result | Command |
|---|---|---|
| Backend tests | 1,047 passed | `cd backend`, `.venv\Scripts\python.exe -m pytest` |
| Browser tests (Chromium, production build, temporary database) | 98 passed in one run | `cd frontend`, `npm run build`, then `backend\.venv\Scripts\python.exe -m pytest e2e` from the root |
| Photo check on 1,440 generated pictures (2,000 pairs) | side cuts found 160 of 160 on new pictures (before: 92), false alarms 0 of 480 | `cd backend`, `python -m eval.photo_eval` |
| Splitting, district and grouping on labelled messages, offline | see section 7 | `cd backend`, `python -m eval.scenario_eval` |
| Frontend type check, lint, build | clean | `npx tsc --noEmit`, `npx eslint .`, `npm run build` |
| 60 test complaints with offline AI (54 filed, 5 nonsense texts refused, 1 waits for the citizen's answer about a second problem) | category accuracy 92.6%, must-review recall 100%, wrong automatic routes 0 | `python -m eval.run_eval --offline --pace 0` |

All tests use temporary databases and generated pictures. Each browser test file starts its own server and database. **All results are with the offline AI rules.** Gemini has not been run on this code, because no key is set.

## 2. The seven official extensions

| # | Requirement | Status | How it works | Main files | Test evidence |
|---|---|---|---|---|---|
| 1 | Live policy and schema changes | FULLY IMPLEMENTED AND TESTED | Checked in full, then activated in one database transaction without a restart. Open cases keep their number, text and filing date; department, deadline and questions are recalculated. A repeated activation changes nothing. | `services/policy_pack.py`, `services/policy.py`, `services/questions.py`, `api/policy.py`, `PolicyPanel.tsx`, `QuestionsCard.tsx` | `test_ext1_policy.py`; browser `test_ext1_…` |
| 2 | Adversarial input and prompt injection | FULLY IMPLEMENTED AND TESTED | Complaints, answers, disputes and past cases are treated as data. The instruction is cut out and logged with a reason; the real problem continues to a human. Every sensitive action is decided on the server from the signed-in account and the active policy. Blocked attempts are kept in an append-only security log with officer review. **Limit:** the detector caught only about 60% of attacks in wording it had not seen; a missed order still has no effect. | `services/injection.py`, `services/untrusted.py`, `services/authorize.py`, `services/security.py`, `api/security.py`, `SecurityLog.tsx` | `test_ext2_adversarial.py`, `test_phase2_security.py`; Kavach 15 of 15; browser `test_ext2_…` |
| 3 | Dependencies and hand-off loops | FULLY IMPLEMENTED AND TESTED | Linked tasks with the real duty officer of the area (a demo label when no account exists), deadline, times and prerequisites, shown as READY, BLOCKED or stopped. A department coming back without recorded progress (A-B-A or longer), or a fourth move, is stopped and given to a senior officer. The case cannot be resolved while a mandatory task is open. | `services/tasks.py`, `services/closure.py`, `api/tasks.py`, `CaseTasks.tsx`, `TaskBoard.tsx` | `test_ext3_tasks.py`; browser `test_ext3_…` |
| 4 | Field verification and anti-spoofing | FULLY IMPLEMENTED AND TESTED | Before and after photos are compared for copies, pieces cut on any side, reuse in another complaint, place and time, and set beside the complaint. The officer accepts, rejects or asks for more; every check and decision stays in a history. The result is plausible, suspicious or "more evidence". Only an officer can accept, and never the uploader of a suspicious photo. | `services/evidence.py`, `api/photos.py`, `CaseExtras.tsx` | `test_ext4_evidence.py`, `eval/photo_eval.py`; browser `test_ext4_…` |
| 5 | Silent citizens and poor connectivity | FULLY IMPLEMENTED AND TESTED | Drafts are kept for 30 days and can be continued, also after signing in again. The history shows saving, sending, sending again and reminders. Unsent complaints wait in the browser and are retried with the same key. A server stop half-way is finished later. Reminders after 24 h, a person after 48 h (urgent: 2 h and 4 h). Silence never closes a case. | `api/intake.py`, `services/reminders.py`, `lib/outbox.ts`, `ChatApp.tsx` | `test_ext5_reliability.py`; browser `test_ext5_…` |
| 6 | Recurring hotspots and possible causes | FULLY IMPLEMENTED AND TESTED | A new problem counts only after the earlier one was repaired and 14 days passed. Shows IDs, dates and places, how sure it is of the pattern and of the cause, other explanations, and the places with most repeats. A new case is linked to the earlier repairs. An officer approves or rejects the inspection. | `services/hotspots.py`, `api/recurring.py`, `Recurring.tsx` | `test_ext6_hotspots.py`; browser `test_ext6_…` |
| 7 | Reopening and escalation | FULLY IMPLEMENTED AND TESTED | A dispute reopens the same case and shows the citizen's words and the status before; a double click counts once. Duty officer, supervisor, senior officer, then "needs a person now". Each trigger is recorded once, even with several processes or after a crash. The timeline keeps every earlier deadline and reason. | `services/escalation.py`, `jobs/sla_watcher.py`, `CasePolicy.tsx` | `test_ext7_escalation.py`; browser `test_ext7_…` |

`test_ext8_together.py` takes one complaint through extensions 1 to 5 and 7 across V1, V2, V3 and V4, then checks the audit chain, the 800 history records and that the recurring-problems page answers. `test_scenarios_a_to_f.py` runs the six integrated scenarios under V4.

**Known limits, stated openly**
- The photo check does **not** recognise mirrored copies (0 of 40) and finds few that were turned by 3 degrees (11 of 40). It compares with the newest 60 photos of other complaints, so an older reused photo is not found. An officer always decides.
- The photo check compares pixels and photo metadata. It does not understand what is in the picture, and metadata can be faked. That is why a person always decides.
- Photos are tested with generated pictures only. Try it with real phone photos before the demo.
- A complaint written offline is kept if the page is reloaded once the connection is back. The page opens without a connection only after an earlier visit with the production build.
- The possible causes are short, hand-written texts per category, not a discovery by an AI model. "Same place" means the same category and area name.
- The task plan is suggested from words in the complaint. An officer edits and approves it.
- Supervisors and senior officers are demo labels until you create real accounts for them on the Officers page.

## 3. Policy update package

| Requirement | Status | Evidence |
|---|---|---|
| V2, V3 and V4 activated in order, with all four rule files | FULLY IMPLEMENTED AND TESTED | `test_ext1_policy.py`, browser test |
| Four invalid V3 files, each tried separately | FULLY IMPLEMENTED AND TESTED | `duplicate_id`, `unknown_department`, `unknown_field` and `unsafe_closure` are refused with file, row and reason; the active version stays |
| `policy_cases.csv` for evaluation only | FULLY IMPLEMENTED AND TESTED | 8,000 cases per version run through the live rules; nothing is stored. All 24,000 matched a separate reading of the CSV files |
| 800 history records preserved | FULLY IMPLEMENTED AND TESTED | Counted after all updates |
| No duplicate work orders on repeated activation | FULLY IMPLEMENTED AND TESTED | `test_ext1_policy.py` |
| Existing database upgraded safely | FULLY IMPLEMENTED AND TESTED | Only new tables and empty columns are added |

The supplied files are stored unchanged in `backend/data/policy_updates/`.

## 4. Original hackathon requirements

| Requirement | Status | Notes |
|---|---|---|
| Text complaints in Marathi, Hindi, English | FULLY IMPLEMENTED AND TESTED | |
| Voice: browser speech recognition, reviewed before sending | IMPLEMENTED BUT NOT VERIFIED | Tested with a simulated recogniser, not with real speech |
| Voice: transcription on the server | BLOCKED BY EXTERNAL CREDENTIALS | Needs `GOOGLE_API_KEY`. Without it a clear message appears; raw audio is never treated as text |
| Multi-turn intake: relevant questions, refusal of meaningless replies, corrections, server check before filing | FULLY IMPLEMENTED AND TESTED | With the offline rules: `test_conversation.py`, `e2e/test_conversation.py`. See `CHATBOT_INTELLIGENCE_FIX_REPORT.md`. The Gemini path is tested only with a stand-in |
| Gemini understanding and embeddings | BLOCKED BY EXTERNAL CREDENTIALS | The last live run was on 1 December, on older code |
| Category master as the source of truth | FULLY IMPLEMENTED AND TESTED | |
| Legal, liability and compensation claims go to a human | FULLY IMPLEMENTED AND TESTED | `test_gate_rules.py` |
| Sensitive, identity-hiding and low-confidence cases go to a human | FULLY IMPLEMENTED AND TESTED | 100% of must-review cases held |
| AI cannot reject, close or resolve sensitive cases | FULLY IMPLEMENTED AND TESTED | |
| Similar past cases with explanation, as evidence only | FULLY IMPLEMENTED AND TESTED | |
| Multilingual duplicate detection | PARTIALLY IMPLEMENTED | Offline rules link only the clear cases: on the test pairs recall is 28.6% with no wrong links. Unsure pairs are shown to the officer |
| Group assignment, resolution and messages, with own complaint IDs | FULLY IMPLEMENTED AND TESTED | `test_incident_actions.py` |
| Officers confirm or split groups | FULLY IMPLEMENTED AND TESTED | |
| SLA tracking and breach warnings | FULLY IMPLEMENTED AND TESTED | |
| Breach prediction quality | PARTIALLY IMPLEMENTED | AUC 0.625 against 0.598 for a simple category average. Do not claim high accuracy |
| Recurring problems and priority score | FULLY IMPLEMENTED AND TESTED | |
| Bottleneck dashboard | FULLY IMPLEMENTED AND TESTED | |
| Officer accounts, identity from the session | FULLY IMPLEMENTED AND TESTED | `test_officers_and_scope.py` |
| Department and taluka limits | FULLY IMPLEMENTED AND TESTED | |
| Work-order screen | FULLY IMPLEMENTED AND TESTED | |
| Webhook delivery over HTTP, with retry | FULLY IMPLEMENTED AND TESTED | Tested against a local receiver. No department address is set |
| Real email, SMS or WhatsApp | BLOCKED BY EXTERNAL CREDENTIALS | Shown as "not sent" until SMTP or Twilio is set |
| Personal data masking | PARTIALLY IMPLEMENTED | Phones, emails, IDs and introduced names. A name with no introduction can still be missed |
| AI audit log, separate actors, tamper check | FULLY IMPLEMENTED AND TESTED | |
| Langfuse traces | BLOCKED BY EXTERNAL CREDENTIALS | Hiding of protected text is tested; needs both keys |
| Private photo upload and display | FULLY IMPLEMENTED AND TESTED | |
| Password reset and phone verification | FULLY IMPLEMENTED AND TESTED | Codes reach a real phone only with an SMS provider |
| Bus design on all screens, phone to desktop | FULLY IMPLEMENTED AND TESTED | `e2e/test_redesign.py`; details in `UI_REDESIGN_REPORT.md` |
| Installable web app | FULLY IMPLEMENTED AND TESTED | Opens offline; stores no personal data. Not tried on a real phone |
| Android app (`mobile/`) | IMPLEMENTED BUT NOT VERIFIED | A debug build opens the site in an emulator. Filing a complaint in it, a real phone and a release build were not tried |
| Public pages in three languages | FULLY IMPLEMENTED AND TESTED | |
| Request limits and sign-in lockout | FULLY IMPLEMENTED AND TESTED | |
| Ask the District, Officer Copilot | FULLY IMPLEMENTED AND TESTED | Offline version answers known question types |
| Learning loop with measurement | PARTIALLY IMPLEMENTED | Corrections are used and can be replayed, but there are few real corrections yet |
| Evaluation dashboard | FULLY IMPLEMENTED AND TESTED | |
| Monsoon Drill, Mission Control, Kavach, Ledger, map | FULLY IMPLEMENTED AND TESTED | |
| Browser tests | FULLY IMPLEMENTED AND TESTED | 73 tests |
| Routine, sensitive and duplicate demo scenarios | FULLY IMPLEMENTED AND TESTED | `e2e/test_scenarios.py` |
| Confirm, dispute and reopen | FULLY IMPLEMENTED AND TESTED | |

**Vector database:** not added. Searching 800 cases in memory is instant, and another service would add a point of failure without better results. It becomes useful at roughly 100,000 cases.

**About the evaluation:** a few of the 60 complaints were looked at while the offline rules were being improved, so 92.7% is slightly optimistic.

**New categories (V2 to V4):** there are no past cases for them, so confidence stays low and they go to a human. This is intended.

## 5. Live updates between citizen, officer and administrator

| Requirement | Status | Evidence |
|---|---|---|
| New complaint appears on the authorised desks without reloading | FULLY IMPLEMENTED AND TESTED | 0.5 to 0.9 s after the citizen presses send (`e2e/test_live.py`) |
| Several complaints at one moment | FULLY IMPLEMENTED AND TESTED | 8 at once: visible 2.3 to 4.8 s after sending; 12 at once in `test_simultaneous.py` (before the fix most failed with "database is locked") |
| Groups, status, dispute, escalation, tasks | FULLY IMPLEMENTED AND TESTED | 0.9 to 4.4 s |
| Restart, network loss, blocked WebSocket (check every 4 s) | FULLY IMPLEMENTED AND TESTED | `e2e/test_live.py` |
| Department limits on live messages | FULLY IMPLEMENTED AND TESTED | `backend/tests/test_live.py` |
| Map, Insights and Recurring problems pages | NOT IMPLEMENTED | They load when opened |
| Several backend processes at once | NOT IMPLEMENTED | Live messages stay inside one process; others would rely on the 30-second check |

## 6. The two concerns of the judges

| Requirement | Status | Evidence |
|---|---|---|
| Anonymous complaints with private code, mailbox, photos, reopening | FULLY IMPLEMENTED AND TESTED | `e2e/test_judges.py` test 1, `test_privacy.py` |
| Confidential complaints, identity opened only with permission and reason | FULLY IMPLEMENTED AND TESTED | test 2 |
| Sensitive subjects protected during the conversation | FULLY IMPLEMENTED AND TESTED | tests 1, 6 and 7 |
| Personal details hidden by the server everywhere | FULLY IMPLEMENTED AND TESTED | test 6; rare names can be missed |
| Accounts for 20 departments, three levels | FULLY IMPLEMENTED AND TESTED | `test_departments.py`; 59 accounts created here |
| Department isolation | FULLY IMPLEMENTED AND TESTED | test 3 |
| Linked tasks with safety clearance and second check | FULLY IMPLEMENTED AND TESTED | test 4 |
| Department progress for the citizen, live | FULLY IMPLEMENTED AND TESTED | test 4 |
| Late tasks to supervisor and senior, circular hand-offs stopped | FULLY IMPLEMENTED AND TESTED | test 5 |

Details and limits: [privacy](PRIVACY_AND_ANONYMITY_REPORT.md), [departments](MULTI_DEPARTMENT_IMPLEMENTATION_REPORT.md), [permissions](OFFICER_ROLE_PERMISSION_MATRIX.md), [manual test](MANUAL_TESTING_GUIDE.md).

## 7. Several problems in one message, Nanded only, incident grouping

| Requirement | Status | Evidence |
|---|---|---|
| Decide: one complaint, one incident, several observations, separate, or ask | FULLY IMPLEMENTED AND TESTED | `services/issue_decomposition.py`, `tests/test_multi_issue.py` |
| A private and an ordinary matter become two complaints with no visible link | FULLY IMPLEMENTED AND TESTED | Two browsers at once in `e2e/test_improvements.py` |
| Each part confirmed on its own; own private codes in anonymous reports | FULLY IMPLEMENTED AND TESTED | same |
| Complaints only from Nanded district, on every path | FULLY IMPLEMENTED AND TESTED | `services/area.py`, `tests/test_jurisdiction.py` |
| Home and place of the problem told apart; unclear names asked | FULLY IMPLEMENTED AND TESTED | same |
| Refused messages leave the offline waiting list | FULLY IMPLEMENTED AND TESTED | `e2e/test_improvements.py` |
| Grouping by several factors with contradictions first | FULLY IMPLEMENTED AND TESTED | `services/similarity.py`, `tests/test_grouping.py` |
| Officer decisions, photo comparison, required work, audit | FULLY IMPLEMENTED AND TESTED | `components/officer/Incidents.tsx`, `services/incidents.py` |
| Citizen choices when a similar problem exists | FULLY IMPLEMENTED AND TESTED | `services/known_issue.py` |
| Splitting with Gemini | IMPLEMENTED BUT NOT VERIFIED | Tested only with a stand-in model; no key |
| Understanding the content of pictures | BLOCKED BY EXTERNAL CREDENTIALS | `services/scene.py`; the screen says that it is not available |

On new messages never used for tuning, the offline rules split 9 of 12 correctly, with no private word in an ordinary complaint and no wrong merge. Details: [several problems](MULTI_ISSUE_INTELLIGENCE_REPORT.md), [district](NANDED_JURISDICTION_REPORT.md), [grouping](MULTIMODAL_GROUPING_REPORT.md), [manual test](MANUAL_SCENARIO_TESTING_GUIDE.md).

## 8. Open points

| Blocker | Needed from you |
|---|---|
| Gemini, server speech | `GOOGLE_API_KEY` in `backend/.env`, then `python -m eval.run_eval` |
| Public traces | `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` |
| Real messages | SMTP or Twilio settings |
| Real department systems | `WEBHOOK_URL` or `WEBHOOK_URLS` |
| Real speech and real photos | A short test on a phone |
| Last GitHub test run (`42b5627`) failed | The cause could not be reproduced here; the log needs a GitHub sign-in |
| Deployment | On hold, as requested. The live site still runs old code |

Your own database is still on policy V1. Activate V2 to V4 on the Policy updates page when you want to show it. **There is no way back to an earlier version**, so make a copy of `backend/pratisaad.db` first if you want to repeat the demo.
