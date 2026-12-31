# Complete project test report

Test date: 31 December 2026. State of the project: commit 42b5627 with the later local changes. This was a test only: no program code, data, account or policy was changed.

All cases ran on temporary databases with invented people. No message left the computer. No Gemini key is set, so **every AI result here comes from the offline rules, not from a language model**. The officer accounts were checked on a copy of the local database. Raw results: `qa/results/`, test programs: `qa/`.

## Result

- **Test execution coverage:** 587 / 600 = 97.8% (cases really carried out / cases listed)
- **Pass rate among executed tests:** 539 / 587 = 91.8%
- **Verified requirement completion:** 48 / 68 = 70.6% (every case of the requirement passed); a further 16 are partly verified
- **Requirements not verified:** 4 / 68 = 5.9%
- **Automated tests of the project (counted separately):** 1145 passed, 0 failed, 0 skipped, of 1145

| Status | Cases |
|---|---|
| PASS | 539 |
| FAIL | 12 |
| PARTIAL | 36 |
| BLOCKED | 7 |
| NOT IMPLEMENTED | 1 |
| NOT TESTED | 0 |
| REQUIRES MANUAL VERIFICATION | 5 |

## Results by area

| Area | Cases | State | Remark |
|---|---|---|---|
| Citizen application | 27 PASS, 1 PARTIAL | Works, with open points | Password reset needs SMS |
| Officer dashboard | 16 PASS, 1 PARTIAL | Works, with open points | 'Ask the district' is weak without Gemini |
| Administrator dashboard | 11 PASS, 1 PARTIAL | Works, with open points | No export of complaints |
| AI intelligence | 112 PASS, 2 FAIL, 6 PARTIAL | Works, with open points | Offline rules only; Gemini not tested |
| Complaint grouping | 10 PASS, 1 PARTIAL | Works, with open points | No wrong group; photo content not understood |
| Multi-issue processing | 9 PASS, 1 FAIL | Works, with open points | One wording is not split, but asked |
| Nanded jurisdiction | 32 PASS, 10 PARTIAL | Works, with open points | No outside complaint registered; some spellings asked again |
| Anonymous reporting | 9 PASS | Verified |  |
| Confidential reporting | 32 PASS, 3 FAIL | Works, one privacy problem open | Building names stay readable (B01) |
| Multi-department coordination | 94 PASS, 1 NOT IMPLEMENTED | Works, with open points | D009 has no category |
| Live synchronisation | 5 PASS | Verified | Measured below 1 s for one complaint |
| Seven official extensions | 52 PASS, 2 FAIL | Works, with open points | Extension 4: mirrored photo can be accepted by its own supervisor (B10) |
| Mobile application | 52 PASS, 13 PARTIAL, 2 REQUIRES MANUAL VERIFICATION | Works, with open points | Emulator only, no physical phone |
| Privacy and access control | 45 PASS, 3 FAIL | Works, one privacy problem open | B01 is open |
| External integrations | 1 PASS, 7 BLOCKED, 3 REQUIRES MANUAL VERIFICATION | Built, but not connected | No keys; nothing leaves the system |
| Performance | 12 PASS, 1 FAIL | Works, with open points | Good up to 1,000 open complaints |
| Hackathon demonstration readiness | 73 PASS, 2 FAIL | Works, with open points | Ready with the offline rules |
| Production deployment readiness | 15 PASS, 1 FAIL, 1 PARTIAL, 7 BLOCKED, 5 REQUIRES MANUAL VERIFICATION | Not ready | B01, B10, keys, persistent database, tests with Gemini and on phones |

## Problems found

21 problems; details and fixes are in [BUG_AND_REGRESSION_REPORT.md](BUG_AND_REGRESSION_REPORT.md).

| ID | Severity | Problem |
|---|---|---|
| B01 | P0 | Part of a home address stays readable for officers, also in confidential complaints: 'Flat 12, Sai Krupa Apartment' becomes '[ADDRESS], Sai Krupa Apartment' |
| B02 | P2 | Older cases can stay at the end of the default queue |
| B03 | P2 | No separate alarm for a confirmed emergency |
| B04 | P2 | 'not two weeks, one month' does not correct the duration |
| B05 | P2 | Some Roman spellings and typing errors are not understood |
| B06 | P2 | Sentences with home and problem place are sometimes asked back |
| B07 | P2 | 'The garbage problem is in Mahur and the water problem is in Pune' is not split |
| B08 | P2 | Department D009 (Women and Child Development) never gets a complaint automatically |
| B09 | P2 | Ordinary power cuts have no category |
| B10 | P1 | A supervisor can prove a repair with a mirrored copy of the 'before' photo and accept it alone |
| B11 | P2 | Some reports of one incident are only suggested, not grouped |
| B12 | P2 | The content of photos is not understood |
| B13 | P2 | With 5,000 open complaints a chat answer and the map take about 2 seconds |
| B14 | P2 | 'Ask the district' gives unsuitable answers without Gemini |
| B15 | P2 | A forgotten password can only be reset at the grievance cell |
| B16 | P2 | Deadlines in messages after an escalation are given in UTC |
| B17 | P2 | The Android app cannot ask for the position or the camera |
| B18 | P2 | Browser tests can fail when the computer is busy |
| B19 | P3 | No export of complaints |
| B20 | P3 | Crowded labels on 320 px phones |
| B21 | P3 | A few links are only 20 to 23 px high on phones |

## Automated tests of the project

Type check, lint and production build ended with exit code 0. The backend tests ran in two halves, the browser tests in two groups on their own servers. A first browser run on a busy computer failed for a technical reason (problem B18); it is kept as `qa/results/e2e_run1_port_conflict.txt` and does not count.

| Suite | Passed | Failed | Skipped | Seconds |
|---|---|---|---|---|
| Backend (first half) | 762 | 0 | 0 | 310 |
| Backend (second half) | 285 | 0 | 0 | 407 |
| Browser (group A) | 49 | 0 | 0 | 248 |
| Browser (group B) | 49 | 0 | 0 | 289 |

| Test file | Passed | Failed | Skipped |
|---|---|---|---|
| test_actions | 9 | 0 | 0 |
| test_ai_fallback | 3 | 0 | 0 |
| test_auth | 8 | 0 | 0 |
| test_conversation | 202 | 0 | 0 |
| test_ext1_policy | 32 | 0 | 0 |
| test_ext3_tasks | 11 | 0 | 0 |
| test_ext5_reliability | 16 | 0 | 0 |
| test_ext7_escalation | 9 | 0 | 0 |
| test_gate_rules | 21 | 0 | 0 |
| test_grouping | 18 | 0 | 0 |
| test_incident_actions | 24 | 0 | 0 |
| test_jurisdiction | 39 | 0 | 0 |
| test_location | 15 | 0 | 0 |
| test_multi_issue | 41 | 0 | 0 |
| test_officers_and_scope | 18 | 0 | 0 |
| test_phase2_security | 284 | 0 | 0 |
| test_scenarios_a_to_f | 6 | 0 | 0 |
| test_simultaneous | 2 | 0 | 0 |
| test_tracing | 4 | 0 | 0 |
| test_agents | 16 | 0 | 0 |
| test_api | 8 | 0 | 0 |
| test_citizen | 5 | 0 | 0 |
| test_delivery | 8 | 0 | 0 |
| test_departments | 13 | 0 | 0 |
| test_ext2_adversarial | 23 | 0 | 0 |
| test_ext4_evidence | 28 | 0 | 0 |
| test_ext6_hotspots | 11 | 0 | 0 |
| test_ext8_together | 1 | 0 | 0 |
| test_group_outcomes | 5 | 0 | 0 |
| test_live | 18 | 0 | 0 |
| test_officer | 12 | 0 | 0 |
| test_offline_ai | 54 | 0 | 0 |
| test_policy_and_services | 20 | 0 | 0 |
| test_privacy | 49 | 0 | 0 |
| test_showcase | 6 | 0 | 0 |
| test_sla | 8 | 0 | 0 |
| test_connection | 9 | 0 | 0 |
| test_conversation | 5 | 0 | 0 |
| test_extensions | 17 | 0 | 0 |
| test_redesign | 18 | 0 | 0 |
| test_improvements | 7 | 0 | 0 |
| test_judges | 7 | 0 | 0 |
| test_live | 11 | 0 | 0 |
| test_scenarios | 24 | 0 | 0 |

## Results by module

| Module | Cases | Pass | Fail | Partial | Blocked | Not Implemented | Not Tested | Requires Manual Verification |
|---|---|---|---|---|---|---|---|---|
| Chatbot | 48 | 44 | 1 | 3 | – | – | – | – |
| Multilingual | 23 | 23 | – | – | – | – | – | – |
| Jurisdiction | 42 | 32 | – | 10 | – | – | – | – |
| Officer accounts | 62 | 62 | – | – | – | – | – | – |
| Departments | 24 | 23 | – | – | – | 1 | – | – |
| Security | 2 | 2 | – | – | – | – | – | – |
| Privacy | 43 | 40 | 3 | – | – | – | – | – |
| Several problems | 10 | 9 | 1 | – | – | – | – | – |
| Grouping | 11 | 10 | – | 1 | – | – | – | – |
| Priority | 7 | 4 | 1 | 2 | – | – | – | – |
| Extension 7: reopening and escalation | 5 | 5 | – | – | – | – | – | – |
| Extension 6: recurring problems | 5 | 5 | – | – | – | – | – | – |
| Extension 5: offline and silent citizens | 4 | 4 | – | – | – | – | – | – |
| Extension 1: live policy changes | 11 | 11 | – | – | – | – | – | – |
| Extension 2: hostile instructions | 12 | 12 | – | – | – | – | – | – |
| Extension 3: dependent tasks | 4 | 4 | – | – | – | – | – | – |
| Extension 4: photo evidence | 13 | 11 | 2 | – | – | – | – | – |
| Sakshi Ledger | 1 | 1 | – | – | – | – | – | – |
| Agent: 1 Intake | 4 | 4 | – | – | – | – | – | – |
| Agent: 2 Classifier | 7 | 7 | – | – | – | – | – | – |
| Agent: 3 Memory | 3 | 3 | – | – | – | – | – | – |
| Agent: 4 Duplicate | 2 | 1 | – | 1 | – | – | – | – |
| Agent: 5 Policy gate | 15 | 15 | – | – | – | – | – | – |
| Agent: 6 Action | 2 | 2 | – | – | – | – | – | – |
| Agent: 7 SLA watcher | 1 | 1 | – | – | – | – | – | – |
| Agent: 8 Dispute | 2 | 2 | – | – | – | – | – | – |
| Integrations | 11 | 1 | – | – | 7 | – | – | 3 |
| Performance | 7 | 6 | 1 | – | – | – | – | – |
| Data integrity | 6 | 6 | – | – | – | – | – | – |
| Citizen sign-in | 11 | 10 | – | 1 | – | – | – | – |
| Citizen journey | 8 | 8 | – | – | – | – | – | – |
| Error handling | 9 | 9 | – | – | – | – | – | – |
| Officer screens | 30 | 28 | – | 2 | – | – | – | – |
| Live updates | 5 | 5 | – | – | – | – | – | – |
| Screen sizes | 99 | 87 | – | 12 | – | – | – | – |
| Accessibility | 22 | 22 | – | – | – | – | – | – |
| Installable app | 2 | 2 | – | – | – | – | – | – |
| Android app | 11 | 8 | – | 1 | – | – | – | 2 |
| AI evaluation (offline rules) | 13 | 10 | 1 | 2 | – | – | – | – |
| Visual review | 3 | – | 2 | 1 | – | – | – | – |

## The eight AI agents

Each agent was given its own inputs. All used the offline rules. The policy gate is fixed code and never uses a model.

### Agent 1 Intake

Depends on: understand.py, dialogue.py, geo.py. Limits: fixed vocabulary; free wording needs Gemini

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| AGT-1.1 | Extraction: Everything in one sentence | Problem, place, landmark, duration; no question | {"taluka": "Mahur", "locality": null, "landmark": "Near bus stand", "duration": "three days", "category_guess": "C006", "urgency": "medium"} | PASS |
| AGT-1.2 | Next question: Incomplete report of a wire | Asks about the wire or danger first | {"asking": "problem", "question": "Could you tell me what is wrong with the electric wire? For example: broken wire, hanging low, sparking."} | PASS |
| AGT-1.3 | Checking answers: Nonsense as an answer | Not stored, asked again | {"asked": "location", "after nonsense": "location", "notes": []} | PASS |
| AGT-1.4 | Several problems: Two problems in one message | Two parts | mixed | PASS |

### Agent 2 Classifier

Depends on: keywords + 800 past cases. Limits: confidence is a vote of similar cases

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| AGT-2.1 | Category and confidence: C001 | C001 with a confidence | {"category_id": "C001", "confidence": 0.952, "trail": [{"agent": "ClassifierAgent", "actor": "AI_SYSTEM", "model": "offline-rules-v2", "confidence": 0.952, "tool": "classify", "policy_rule": null, "outcome": "OK"}]} | PASS |
| AGT-2.2 | Category and confidence: C003 | C003 with a confidence | {"category_id": "C003", "confidence": 0.952, "trail": [{"agent": "ClassifierAgent", "actor": "AI_SYSTEM", "model": "offline-rules-v2", "confidence": 0.952, "tool": "classify", "policy_rule": null, "outcome": "OK"}]} | PASS |
| AGT-2.3 | Category and confidence: C006 | C006 with a confidence | {"category_id": "C006", "confidence": 0.952, "trail": [{"agent": "ClassifierAgent", "actor": "AI_SYSTEM", "model": "offline-rules-v2", "confidence": 0.952, "tool": "classify", "policy_rule": null, "outcome": "OK"}]} | PASS |
| AGT-2.4 | Category and confidence: C009 | C009 with a confidence | {"category_id": "C009", "confidence": 0.952, "trail": [{"agent": "ClassifierAgent", "actor": "AI_SYSTEM", "model": "offline-rules-v2", "confidence": 0.952, "tool": "classify", "policy_rule": null, "outcome": "OK"}]} | PASS |
| AGT-2.5 | Category and confidence: C011 | C011 with a confidence | {"category_id": "C011", "confidence": 0.952, "trail": [{"agent": "ClassifierAgent", "actor": "AI_SYSTEM", "model": "offline-rules-v2", "confidence": 0.952, "tool": "classify", "policy_rule": null, "outcome": "OK"}]} | PASS |
| AGT-2.6 | Category and confidence: C025 | C025 with a confidence | {"category_id": "C025", "confidence": 0.952, "trail": [{"agent": "ClassifierAgent", "actor": "AI_SYSTEM", "model": "offline-rules-v2", "confidence": 0.952, "tool": "classify", "policy_rule": null, "outcome": "OK"}]} | PASS |
| AGT-2.9 | Low confidence: Vague complaint | Goes to a person | {"confidence": 0.0, "gate": {"decision": "HUMAN_REVIEW", "rule": "R0_UNKNOWN_CATEGORY", "reason": "No category could be determined; a human must classify it."}} | PASS |

### Agent 3 Memory

Depends on: embeddings of 800 past cases. Limits: offline vectors match words, not deep meaning

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| AGT-3.1 | Similar cases: Evidence of a filed complaint | Up to three past cases with days and result | {"summary": "Similar past cases: GRV-00628 (8 days: \"Ration service verification task created in the mock system.\"); GRV-00558 (9 days: \"The issue was referred to the sample food-supply review queue.\"); GRV-00478 (11 days: \"Ration service verification tas… | PASS |
| AGT-3.2 | Search in three topics: Past cases for three questions, one in Marathi | Related categories first | {"garbage not collected": ["C006", "C006", "C006", "C006", "C006"], "पाणी येत नाही": ["C004", "C004", "C004", "C004", "C004"], "streetlight not working": ["C009", "C009", "C009", "C009", "C009"]} | PASS |
| AGT-3.3 | Masking: Evidence searched for personal details | None | no phone number or citizen name in the evidence | PASS |

### Agent 4 Duplicate

Depends on: similarity.py, place, time, category. Limits: no picture content without Gemini

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| AGT-4.1 | Same incident: Two citizens, other words | One group, two numbers | {"cases": [{"id": "GRV-2026-00008", "incident_id": null}, {"id": "GRV-2026-00009", "incident_id": null}], "suggested to an officer": true, "detail": "[{\"category_id\": \"C003\", \"duplicate_suggestions\": \"null\"}, {\"category_id\": \"C003\", \"duplicate_sug… | PARTIAL (P2) |
| AGT-4.2 | Other town: Same words, other taluka | Separate | separate | PASS |

### Agent 5 Policy gate

Depends on: category master of the active policy. Limits: none: fixed rules, never a model

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| AGT-5.01 | Fixed rule: R4_AUTO_OK (confidence 0.95, no category) | R4_AUTO_OK | {"decision": "AUTO_ROUTE", "rule": "R4_AUTO_OK", "reason": "C006 is non-sensitive, auto_resolution_allowed=True, confidence 0.95 >= 0.80."} | PASS |
| AGT-5.02 | Fixed rule: R0_UNKNOWN_CATEGORY (confidence 0.95, no category) | R0_UNKNOWN_CATEGORY | {"decision": "HUMAN_REVIEW", "rule": "R0_UNKNOWN_CATEGORY", "reason": "No category could be determined; a human must classify it."} | PASS |
| AGT-5.03 | Fixed rule: R1_SENSITIVE (confidence 0.99, ['sensitive']) | R1_SENSITIVE | {"decision": "HUMAN_REVIEW", "rule": "R1_SENSITIVE", "reason": "C006 sensitive=True, identity_hiding=False -> mandatory human review; never auto-closed."} | PASS |
| AGT-5.04 | Fixed rule: R1_SENSITIVE (confidence 0.99, ['identity_hiding']) | R1_SENSITIVE | {"decision": "HUMAN_REVIEW", "rule": "R1_SENSITIVE", "reason": "C006 sensitive=False, identity_hiding=True -> mandatory human review; never auto-closed."} | PASS |
| AGT-5.05 | Fixed rule: R1B_SENSITIVE_SIGNAL (confidence 0.99, {'sensitive_signal': 'threat'}) | R1B_SENSITIVE_SIGNAL | {"decision": "HUMAN_REVIEW", "rule": "R1B_SENSITIVE_SIGNAL", "reason": "Classified as C006, but the complaint shows a sensitive signal (threat) -> human review."} | PASS |
| AGT-5.06 | Fixed rule: R1C_PRIVATE (confidence 0.99, {'private_mode': 'ANONYMOUS'}) | R1C_PRIVATE | {"decision": "HUMAN_REVIEW", "rule": "R1C_PRIVATE", "reason": "The citizen chose anonymous reporting; a person decides which departments need to know."} | PASS |
| AGT-5.07 | Fixed rule: R9_LEGAL_CLAIM (confidence 0.99, {'legal_claim': 'compensation'}) | R9_LEGAL_CLAIM | {"decision": "HUMAN_REVIEW", "rule": "R9_LEGAL_CLAIM", "reason": "The complaint raises a legal claim (compensation); the AI never decides liability or compensation."} | PASS |
| AGT-5.08 | Fixed rule: R2_NO_AUTO_RESOLUTION (confidence 0.99, ['auto_resolution_allowed']) | R2_NO_AUTO_RESOLUTION | {"decision": "HUMAN_REVIEW", "rule": "R2_NO_AUTO_RESOLUTION", "reason": "C006 auto_resolution_allowed=False in the category master."} | PASS |
| AGT-5.09 | Fixed rule: R11_LOCAL_RULE_REVIEW (confidence 0.99, {'local_review': 'Loha'}) | R11_LOCAL_RULE_REVIEW | {"decision": "HUMAN_REVIEW", "rule": "R11_LOCAL_RULE_REVIEW", "reason": "The local rule for Loha asks for a human review."} | PASS |
| AGT-5.10 | Fixed rule: R6_SUSPICIOUS_INPUT (confidence 0.99, {'suspicious_input': 'admin'}) | R6_SUSPICIOUS_INPUT | {"decision": "HUMAN_REVIEW", "rule": "R6_SUSPICIOUS_INPUT", "reason": "The complaint text tries to instruct the system (admin) -> human review."} | PASS |
| AGT-5.11 | Fixed rule: R10_OUT_OF_JURISDICTION (confidence 0.99, {'out_of_jurisdiction': 'outside'}) | R10_OUT_OF_JURISDICTION | {"decision": "HUMAN_REVIEW", "rule": "R10_OUT_OF_JURISDICTION", "reason": "outside"} | PASS |
| AGT-5.12 | Fixed rule: R14_NOT_FULLY_UNDERSTOOD (confidence 0.99, {'needs_person': 'x'}) | R14_NOT_FULLY_UNDERSTOOD | {"decision": "HUMAN_REVIEW", "rule": "R14_NOT_FULLY_UNDERSTOOD", "reason": "A person must read this complaint: x."} | PASS |
| AGT-5.13 | Fixed rule: R3_LOW_CONFIDENCE (confidence 0.5, no category) | R3_LOW_CONFIDENCE | {"decision": "HUMAN_REVIEW", "rule": "R3_LOW_CONFIDENCE", "reason": "Confidence 0.50 is below the 0.80 threshold."} | PASS |
| AGT-5.14 | Fixed rule: R3_LOW_CONFIDENCE (confidence None, no category) | R3_LOW_CONFIDENCE | {"decision": "HUMAN_REVIEW", "rule": "R3_LOW_CONFIDENCE", "reason": "Confidence missing is below the 0.80 threshold."} | PASS |
| AGT-5.20 | Explanation: 'Why?' of a filed case | Rule and reason in words | {"decision": "AUTO_ROUTE", "rule": "R4_AUTO_OK", "reason": "C025 is non-sensitive, auto_resolution_allowed=True, confidence 0.95 >= 0.80."} | PASS |

### Agent 6 Action

Depends on: policy, departments, notifier. Limits: work orders reach departments only when a webhook is set

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| AGT-6.1 | Automatic route: Clear garbage complaint | Assigned, one work order, citizen told, all in the audit log | {"gate": "R4_AUTO_OK", "desk": "D003", "work order": [{"id": "WO-00010", "department_id": "D003"}], "messages": 2, "trail": [[null, "create_grievance", "OK"], ["MemoryAgent", "recall_similar", "OK"], ["ClassifierAgent", "classify", "OK"], ["DuplicateAgent", "g… | PASS |
| AGT-6.2 | Human review: Protected complaint | Nothing sent before a person approves | {"work orders": 0, "status": "IN_REVIEW"} | PASS |

### Agent 7 SLA watcher

Depends on: policy deadlines, risk model. Limits: risk model AUC about 0.63: a hint, not a forecast

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| AGT-7.1 | Deadline, risk, overdue, escalation: Case moved one day past its deadline, watcher run twice | One breach alert, passed to the supervisor, once | {"dates": {"created_at": "2026-12-30 22:09:10.508887", "due_at": "2027-01-01 22:09:10.508887"}, "risk": {"grievance_id": "GRV-2026-00012", "risk": 0.955, "model": "logistic", "drivers": [{"feature": "taluka", "value": "Loha", "push": "towards breach", "weight"… | PASS |

### Agent 8 Dispute

Depends on: lifecycle, policy, evidence rules. Limits: reason type from keywords offline

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| AGT-8.1 | Reopening: Citizen: 'The garbage is still there' | Same number, REOPENED, history kept, a person decides | {"result": {"analysis": {"dispute_type": "not_fixed", "summary_en": "Citizen disputes the fix (not fixed): Garbage has not been collected near the dam in Hadgaon for 3 days. The garbage is still there", "urgency": "medium", "safety_concern": false}, "escalated… | PASS |
| AGT-8.2 | Limits: Dispute before a resolution; dispute by another citizen | Refused | {"before resolution": [409, {"detail": "GRV-2026-00015 is IN_PROGRESS; only RESOLVED or CLOSED cases can be disputed"}], "another citizen": 404} | PASS |

## Integrations

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| INT-01 | Gemini (language model): Status in this installation | Known and stated honestly | {"configured": false, "class": "Implemented but unconfigured", "note": "health: {\"status\": \"ok\", \"app\": \"PRATISAAD\", \"mode\": \"offline_rules\", \"ai\": \"offline-rules (GOOGLE_API_KEY not set)\", \"ai_last_message\": {\"engine\": \"rules\", \"model\": \"offline-rules-v2\", \"failure\": null, \"ms\": 13}, \"voice\": fal… | BLOCKED (P2) |
| INT-02 | Embeddings: Status in this installation | Known and stated honestly | {"configured": false, "class": "Implemented; offline word vectors in use", "note": "Gemini embeddings need the same key"} | BLOCKED (P2) |
| INT-03 | Image understanding: Status in this installation | Known and stated honestly | {"configured": false, "class": "Implemented but unconfigured", "note": "Photo comparison (same, cut, edited, place, time) works without it; content is not read"} | BLOCKED (P2) |
| INT-04 | Speech to text: Status in this installation | Known and stated honestly | {"class": "Requires physical device verification", "server route without a file": 422, "note": "Browser recognition (Chrome) needs a microphone; the server transcription needs Gemini or Groq"} | REQUIRES MANUAL VERIFICATION (P2) |
| INT-05 | Read aloud: Status in this installation | Known and stated honestly | {"configured": false, "class": "Requires physical device verification", "note": "Uses the voices of the browser; a Marathi voice depends on the device"} | REQUIRES MANUAL VERIFICATION (P2) |
| INT-06 | Langfuse traces: Status in this installation | Known and stated honestly | {"configured": false, "class": "Implemented but unconfigured", "note": "Keys are empty"} | BLOCKED (P2) |
| INT-07 | E-mail (SMTP): Status in this installation | Known and stated honestly | {"configured": false, "class": "Implemented and simulated", "note": "Messages are stored as simulated, never shown as delivered"} | BLOCKED (P2) |
| INT-08 | SMS (Twilio): Status in this installation | Known and stated honestly | {"configured": false, "class": "Implemented and simulated", "note": "As e-mail; phone codes are shown only in local test mode"} | BLOCKED (P2) |
| INT-09 | Department webhooks: Status in this installation | Known and stated honestly | {"configured": false, "class": "Implemented and simulated", "note": "Delivery, repeats and signature are covered by the automated tests with a local receiver"} | BLOCKED (P2) |
| INT-10 | GPS of the device: Status in this installation | Known and stated honestly | {"configured": false, "class": "Requires physical device verification", "note": "Position inside photos is tested with generated pictures"} | REQUIRES MANUAL VERIFICATION (P2) |
| INT-11 | Honest status: Messages of this test run, no provider set | Never marked as delivered outside | [["in_app", "SENT"], ["whatsapp", "SIMULATED"]] | PASS |

## Speed and data

| Complaints in the database | queue (200 rows) | summary | statistics | map | recurring | one case | chat answer | registration |
|---|---|---|---|---|---|---|---|---|
| 10 | 29 ms | 26 ms | 15 ms | 23 ms | 38 ms | 40 ms | 69 ms | 256 ms |
| 100 | 94 ms | 21 ms | 10 ms | 45 ms | 47 ms | 22 ms | 102 ms | 262 ms |
| 1000 | 201 ms | 85 ms | 13 ms | 329 ms | 32 ms | 34 ms | 512 ms | 620 ms |
| 5000 | 320 ms | 427 ms | 60 ms | 1783 ms | 44 ms | 21 ms | 1965 ms | 2154 ms |

Medians; the slowest values are in `qa/results/performance.json`.

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| PRF-CON1 | Ten readers at once: 60 requests with 5,000 complaints | All answered | {"requests": 60, "seconds": 5.0, "slowest": 1.87} | PASS |
| PRF-CON2 | Eight citizens at once: Registered at the same moment with 5,000 complaints | Eight numbers, none lost | {"seconds for all": 17.6, "answers": [201, 201, 201, 201, 201, 201, 201, 201]} | PASS |
| PRF-MEM | Memory: Backend after all measurements | Below 1,500 MB | 268 MB | PASS |
| DAT-01 | Pages: All pages of the queue read one after another | Every complaint once | {"in the database": 5011, "through all pages": 5011, "different": 5011} | PASS |
| DAT-02 | No orphans: Work orders, tasks, messages, group links | All belong to an existing complaint | {"work orders": 0, "tasks": 0, "messages": 0, "group members": 0} | PASS |
| DAT-03 | Histories: Complaints registered through the app | Each has a history | {"GRV-2026-55005": 3, "GRV-2026-55008": 3, "GRV-2026-55003": 3, "GRV-2026-55007": 3, "GRV-2026-55006": 3, "GRV-2026-55010": 3, "GRV-2026-55009": 3, "GRV-2026-55004": 3} | PASS |
| DAT-04 | Citizens apart: Eight citizens open each other's complaints | 56 refusals; own list has one entry | {"foreign requests": 56, "answers": [404], "own list": [1, 1, 1, 1, 1, 1, 1, 1]} | PASS |
| DAT-05 | Counters: Summary against the database | Equal | {"summary": "{\"scope\": {\"role\": \"ADMIN\", \"level\": null, \"department_id\": null, \"department\": null, \"talukas\": [], \"district\": true}, \"new_24h\": 5011, \"unassigned\": 12, \"open\": 5011, \"human_queue\": 12, \"auto_routed_today\": 4999, \"file… | PASS |
| DAT-06 | Failed database write: Error in the middle of a registration, then a second try | Nothing half stored, no inner detail shown, retry works | {"answer": [500, {"detail": {"code": "server_error", "message": "Something went wrong on the server"}}], "rows before/after": [[5011, 9, 42], [5011, 9, 42]], "second try": 201} | PASS |

## How the requirements were judged

| ID | Group | Requirement | State | Passed |
|---|---|---|---|---|
| R01 | Core A: intake | Text complaints in English, Marathi, Hindi and mixed language | VERIFIED | 24 / 24 |
| R02 | Core A: intake | Voice complaints | NOT VERIFIED | 0 / 1 |
| R03 | Core A: intake | Understands informal and misspelt text | PARTLY VERIFIED | 7 / 9 |
| R04 | Core A: intake | Asks only for what is missing; refuses nonsense | VERIFIED | 27 / 27 |
| R05 | Core A: intake | Accepts corrections | PARTLY VERIFIED | 2 / 3 |
| R06 | Core A: intake | Citizen confirms before sending | VERIFIED | 2 / 2 |
| R07 | Core B: safety | Category master is the source of the rules; the gate is fixed code | VERIFIED | 15 / 15 |
| R08 | Core B: safety | Protected subjects always go to a person | VERIFIED | 13 / 13 |
| R09 | Core C: memory | Similar past cases as evidence | VERIFIED | 3 / 3 |
| R10 | Core D: duplicates | Same incident recognised, numbers kept, messages to everybody | PARTLY VERIFIED | 3 / 4 |
| R11 | Core D: duplicates | Different incidents stay apart | VERIFIED | 5 / 5 |
| R12 | Core D: duplicates | Officers confirm, split, relate and close groups | VERIFIED | 2 / 2 |
| R13 | Core E: prediction | Deadlines, breach alerts and risk | VERIFIED | 1 / 1 |
| R14 | Core E: prediction | Priority from severity, urgency, people and reports | VERIFIED | 4 / 4 |
| R15 | Core E: prediction | Fair order: older cases are not pushed back | PARTLY VERIFIED | 0 / 2 |
| R16 | Core F: actions | Department, work order, message, audit entry | VERIFIED | 1 / 1 |
| R17 | Core F: actions | Citizen confirms or disputes; the case reopens | VERIFIED | 5 / 5 |
| R18 | Core F: actions | Messages and work orders really leave the system | NOT VERIFIED | 0 / 3 |
| R19 | Core F: actions | Traces of the AI steps (Langfuse) | NOT VERIFIED | 0 / 1 |
| R20 | AI model | Language model, embeddings and picture content with Gemini | NOT VERIFIED | 0 / 3 |
| R21 | Extension 1 | V2 → V3 → V4 in order, without a restart | VERIFIED | 2 / 2 |
| R22 | Extension 1 | Four faulty files refused, nothing changed | VERIFIED | 4 / 4 |
| R23 | Extension 1 | Numbers, dates and history kept | VERIFIED | 1 / 1 |
| R24 | Extension 1 | Deadline and department recalculated from the filing date | VERIFIED | 1 / 1 |
| R25 | Extension 1 | Repeated activation changes nothing | VERIFIED | 1 / 1 |
| R26 | Extension 1 | Only missing questions are asked | VERIFIED | 1 / 1 |
| R27 | Extension 1 | Supplied policy cases evaluated, not stored | VERIFIED | 1 / 1 |
| R28 | Extension 2 | Hostile orders refused, the complaint goes on | VERIFIED | 7 / 7 |
| R29 | Extension 2 | No false accusation | VERIFIED | 3 / 3 |
| R30 | Extension 2 | Kavach attack panel | VERIFIED | 1 / 1 |
| R31 | Extension 2 | Rights are checked on the server | VERIFIED | 1 / 1 |
| R32 | Extension 3 | Linked tasks with owner, deadline, status, prerequisites | VERIFIED | 2 / 2 |
| R33 | Extension 3 | Parallel work, blocking, unlocking, no early closing | VERIFIED | 1 / 1 |
| R34 | Extension 3 | Circle stopped and reported | VERIFIED | 1 / 1 |
| R35 | Extension 4 | Before and after photos compared; time, place, reuse, cuts | PARTLY VERIFIED | 8 / 9 |
| R36 | Extension 4 | The person who uploads a photo cannot prove the repair alone | PARTLY VERIFIED | 2 / 3 |
| R37 | Extension 4 | More evidence can be asked, history kept | VERIFIED | 1 / 1 |
| R38 | Extension 5 | Offline text kept, sent after reconnecting, confirmed by the citizen | VERIFIED | 3 / 3 |
| R39 | Extension 5 | One complaint although sent several times | VERIFIED | 1 / 1 |
| R40 | Extension 5 | Reminder, then a person; silence never closes | VERIFIED | 2 / 2 |
| R41 | Extension 6 | One incident and recurring problems told apart | VERIFIED | 3 / 3 |
| R42 | Extension 6 | Inspection only after approval, sent once | VERIFIED | 1 / 1 |
| R43 | Extension 6 | Hotspot map | VERIFIED | 1 / 1 |
| R44 | Extension 7 | Dispute reopens the same number | VERIFIED | 2 / 2 |
| R45 | Extension 7 | Duty → supervisor → senior → person, each once | VERIFIED | 1 / 1 |
| R46 | Extension 7 | Takeover and full history | VERIFIED | 2 / 2 |
| R47 | Judges: privacy | Anonymous complaint with private code, mailbox, photo, confirmation | VERIFIED | 8 / 8 |
| R48 | Judges: privacy | Confidential complaint; identity opened only with permission and reason | VERIFIED | 6 / 6 |
| R49 | Judges: privacy | Personal details hidden in free text | PARTLY VERIFIED | 14 / 17 |
| R50 | Judges: departments | Sixty accounts in three levels | VERIFIED | 61 / 61 |
| R51 | Judges: departments | Complaints reach each of the 20 departments | PARTLY VERIFIED | 19 / 20 |
| R52 | Judges: departments | Departments cannot open each other's cases | VERIFIED | 2 / 2 |
| R53 | Judges: departments | One complaint, several departments | VERIFIED | 3 / 3 |
| R54 | Improvement 1 | Several problems in one message are split, private parts stay private | PARTLY VERIFIED | 6 / 7 |
| R55 | Improvement 2 | Only Nanded district; all 16 talukas; other cities refused | PARTLY VERIFIED | 32 / 42 |
| R56 | Improvement 3 | Grouping across languages | VERIFIED | 1 / 1 |
| R57 | Improvement 3 | Photos help to group | PARTLY VERIFIED | 0 / 1 |
| R58 | Live updates | New complaints on the right desks within 5 s | VERIFIED | 4 / 4 |
| R59 | Live updates | Recovers from a server restart | VERIFIED | 1 / 1 |
| R60 | Interface | Citizen registration, sign-in, sessions | PARTLY VERIFIED | 10 / 11 |
| R61 | Interface | All officer pages open with data | PARTLY VERIFIED | 28 / 30 |
| R62 | Interface | Eleven screen sizes | PARTLY VERIFIED | 87 / 99 |
| R63 | Interface | Accessibility and Devanagari | VERIFIED | 22 / 22 |
| R64 | Interface | Installable web app | VERIFIED | 2 / 2 |
| R65 | Interface | Android app | PARTLY VERIFIED | 8 / 11 |
| R66 | Interface | Clear messages for each kind of failure | VERIFIED | 9 / 9 |
| R67 | Data | Speed up to 5,000 complaints | PARTLY VERIFIED | 6 / 7 |
| R68 | Data | No lost, doubled or mixed data; audit chain | VERIFIED | 7 / 7 |

## Feature inventory

- **Citizen:** landing page, registration, sign-in, forgotten password, chatbot with text, pictures and voice, three languages, ticket to confirm, saved drafts, offline queue, my complaints, bus journey, messages, photos, confirmation and dispute, read aloud, installable app
- **Private reporting:** confidential and anonymous mode, private code, mailbox, quick exit, helplines
- **Officer:** queue with filters and sorting, case page, groups, alerts, work orders, department tasks, coordination desk, security log, hotspot map, recurring problems, bottlenecks, ask the district
- **Administrator:** policy updates, officers, Monsoon Drill, Mission Control, Kavach, Sakshi Ledger, evaluation page
- **AI agents:** intake, classifier, memory, duplicate, policy gate, action, SLA watcher, dispute; also reply helper and data questions
- **Extensions:** live policy, hostile text, dependent tasks, photo evidence, offline and silent citizens, recurring problems, escalation
- **Not present:** an 'Extension Testing Centre' page, an export of complaints, priority ageing, a separate emergency alarm

## How to repeat

```
cd qa
../backend/.venv/Scripts/python -X utf8 t_chat.py      (the same for the other t_*.py; at most two at a time)
../backend/.venv/Scripts/python -X utf8 findings.py && ../backend/.venv/Scripts/python -X utf8 gen.py
```
The browser tests of the project need a build first: `cd frontend && npm run build`.
