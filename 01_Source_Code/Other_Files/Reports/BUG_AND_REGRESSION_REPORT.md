# Problems and regression

Nothing was fixed during this audit. P0 = privacy, data loss, wrong protected routing or unusable; P1 = a core function is broken; P2 = weaker results or missing convenience; P3 = visual.

| Severity | Open |
|---|---|
| P0 | 1 |
| P1 | 1 |
| P2 | 16 |
| P3 | 3 |

| ID | Severity | Problem | Root cause | Suggested fix | Cases |
|---|---|---|---|---|---|
| B01 | P0 | Part of a home address stays readable for officers, also in confidential complaints: 'Flat 12, Sai Krupa Apartment' becomes '[ADDRESS], Sai Krupa Apartment' | services/pii.py: the pattern for flat and house numbers (_HOUSE) ends at the comma, so the building name behind it is not taken. Name, phone, mail, Aadhaar, PAN and bank details are hidden correctly. | Take the building or society name (Apartment, Society, Nagar, Heights, अपार्टमेंट, सोसायटी …) after the number as well; add the three cases as automated tests | PRV-30.13, PRV-41, PRV-42 |
| B02 | P2 | Older cases can stay at the end of the default queue | api/grievances.py:127: equal scores are sorted newest first, and the score has no part for waiting time (priority ageing is not implemented). Late cases are still caught by the breach alert, the escalation and the 'Nearest deadline' order. | Sort equal scores by the nearest deadline; add a small bonus for waiting time or closeness of the deadline | PRI-03, PRI-04 |
| B03 | P2 | No separate alarm for a confirmed emergency | Danger confirmed by the citizen gives a high score, human review and helpline numbers, but no entry in the alerts of the officers | Create an alert for the desk and the supervisor when danger is confirmed | PRI-06 |
| B04 | P2 | 'not two weeks, one month' does not correct the duration | agents/dialogue.py with the offline rules: the 'not A, B' form is understood for places, not for durations. 'Sorry, it is one month' works. | Use the same 'not A, B' rule for durations | CHAT-06.2, CHAT-09 |
| B05 | P2 | Some Roman spellings and typing errors are not understood | The place list has no such spellings (ardhapoor, deglur, naygaon, hadgav, kinvat, mahoor, umari, himayat nagar), and offline rules need the word itself ('garbge not colected'). The chatbot asks again; nothing wrong is stored. | Add the spellings to the place list; allow one wrong letter in long key words; Gemini covers more | CHAT-11.1, CHAT-11.6, JUR-01.02, JUR-01.06, JUR-01.09, JUR-01.10, JUR-01.11, JUR-01.12 |
| B06 | P2 | Sentences with home and problem place are sometimes asked back | 'अमरावतीत राहतो पण माहूरमध्ये …', 'Pune ke paas nahi, Kinwat me …' and 'We shifted from Mumbai; in Umri …' are not among the known 'I live in A, the problem is in B' forms | Add these forms | EVA-22, JUR-04.6, JUR-04.7 |
| B07 | P2 | 'The garbage problem is in Mahur and the water problem is in Pune' is not split | services/issue_decomposition.py does not take '<subject> problem is in <place>' as a problem of its own. The chatbot asks which place is meant; nothing is registered in the wrong district. | Recognise '<subject> problem' as a complaint | MUL-05 |
| B08 | P2 | Department D009 (Women and Child Development) never gets a complaint automatically | No category of the supplied files V1 to V4 names D009 | Decide with the policy owner; until then an administrator assigns such cases by hand | DEP-D009 |
| B09 | P2 | Ordinary power cuts have no category | The supplied category files only know streetlights (C009) and electrical danger (C010). In 'garbage truck does not come and power keeps failing' the second part went to the district cell instead of D005. | Ask the policy owner for a category; do not invent one |  |
| B10 | P1 | A supervisor can prove a repair with a mirrored copy of the 'before' photo and accept it alone | The comparison (services/evidence.py) was built for the same picture, cuts, sizes and brightness. A mirrored copy counts as plausible, and api/photos.py asks for a second person only when a photo was flagged. In the test one supervisor uploaded the copy, accepted it and resolved the case. A duty officer cannot do this, and the citizen must still confirm. Copies turned by 3 degrees are mostly missed as well. | Compare a mirrored version as well; never let the person who uploaded a photo accept it | EVA-31, EXT4-01.8, EXT4-06 |
| B11 | P2 | Some reports of one incident are only suggested, not grouped | Offline word vectors rate 'pipeline is leaking' and 'pipe leakage' too far apart. The officer gets a suggestion; no wrong group was formed in any test. | Repeat with Gemini embeddings; add word forms to the offline concepts | AGT-4.1, EVA-03 |
| B12 | P2 | The content of photos is not understood | Needs Gemini; no key is set. Photos are kept and compared, and the app says that it cannot see their content. | Set GOOGLE_API_KEY and repeat GRP-F with real photos | GRP-F |
| B13 | P2 | With 5,000 open complaints a chat answer and the map take about 2 seconds | For each message known_issue.find_match reads all open complaints of the taluka and compares them one after another. The test is a hard case (625 equal complaints in each of 8 talukas). Registrations run one after another: 8 at the same moment took about 18 seconds. | Keep the vectors in memory or filter by category and place first; not needed below about 1,000 open complaints | PRF-5000 |
| B14 | P2 | 'Ask the district' gives unsuitable answers without Gemini | The offline version picks one of a few ready queries: 'How many complaints are overdue?' answers with the breach rate of past cases, and a question about the weather also gets a table | Answer 'overdue' from open cases; say 'I cannot answer this' for other subjects | SCR-34 |
| B15 | P2 | A forgotten password can only be reset at the grievance cell | The code is sent by SMS and no SMS provider is set. The page says so honestly. | Set the Twilio values | AUTH-08 |
| B16 | P2 | Deadlines in messages after an escalation are given in UTC | services/escalation.py:83 and :103 write the stored time with 'UTC' | Write the time in Asia/Kolkata | VIS-03 |
| B17 | P2 | The Android app cannot ask for the position or the camera | mobile/android AndroidManifest.xml declares only internet and microphone. Photos can still be chosen through the system picker. | Add the permissions if the app should use them | AND-08 |
| B18 | P2 | Browser tests can fail when the computer is busy | e2e/conftest.py restarts the backend without waiting until the old process has released its port. In the first run (other programs running) this gave 16 failures and 15 errors with 'only one usage of each socket address'; the repeat alone passed 98 of 98. | Wait for the free port in Control.start() |  |
| B19 | P3 | No export of complaints | Only the policy evaluation has a CSV export | Decide whether it is wanted; it must follow the privacy rules | SCR-37 |
| B20 | P3 | Crowded labels on 320 px phones | Three labels of the deadline road and the buttons 'Confidential' and 'Anonymous' have no room below about 340 px | Hide the middle label, use smaller padding | VIS-01, VIS-02 |
| B21 | P3 | A few links are only 20 to 23 px high on phones | 'Forgot your password?', 'Create account' and '← Queue' are plain text links | At least 24 px, better 44 px | SIZ-320-case, SIZ-320-login, SIZ-360-case, SIZ-360-login, SIZ-375-case, SIZ-375-login, SIZ-390-case, SIZ-390-login |

## Regression

All existing automated tests passed on the unchanged code, including those for the earlier chatbot, connection, officer sign-in, live update, privacy and grouping corrections.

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

## Every case that did not pass

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| CHAT-09 | Long conversation: 12 messages with small talk, two corrections and extra details | Final facts: road, Kandhar, one month | {"place corrected": true, "duration corrected": false, "asking": null, "ready_to_submit": true, "follow_up_question": null, "notes": ["You're welcome. Is there anything else I can help you with?"], "hint": null, "action": null, "category_guess": "C001", "description_original": "The road is bad near the bus stand in Kandhar. Ther… | PARTIAL (P2) |
| CHAT-11.1 | Spelling and speech mistakes: garbge not colected near bus stand mahur since 3 day | Place Mahur and the problem are understood | {"place found": true, "problem found": false, "asking": "problem", "ready_to_submit": false, "follow_up_question": "What problem would you like to report? Please tell me what is wrong and where.", "notes": [], "hint": null, "action": null, "category_guess": "not recognised", "description_original": "Duration: 3 day.", "taluka": … | PARTIAL (P2) |
| CHAT-11.6 | Spelling and speech mistakes: the gutter water it is coming on the rode in deglur | Place Degloor and the problem are understood | {"place found": false, "problem found": true, "asking": "location", "ready_to_submit": false, "follow_up_question": "Where is this happening? Please tell me the village or area and its taluka, or a nearby landmark.", "notes": [], "hint": null, "action": null, "category_guess": "C008", "description_original": "The gutter water it… | PARTIAL (P2) |
| JUR-01.02 | Taluka accepted: Ardhapur in English, Marathi and Roman spelling 'ardhapoor' | Ardhapur recognised three times | {"en": "Ardhapur", "mr": "Ardhapur", "roman": null, "roman spelling": "ardhapoor"} | PARTIAL (P2) |
| JUR-01.06 | Taluka accepted: Degloor in English, Marathi and Roman spelling 'deglur' | Degloor recognised three times | {"en": "Degloor", "mr": "Degloor", "roman": null, "roman spelling": "deglur"} | PARTIAL (P2) |
| JUR-01.09 | Taluka accepted: Naigaon in English, Marathi and Roman spelling 'naygaon' | Naigaon recognised three times | {"en": "Naigaon", "mr": "Naigaon", "roman": null, "roman spelling": "naygaon"} | PARTIAL (P2) |
| JUR-01.10 | Taluka accepted: Hadgaon in English, Marathi and Roman spelling 'hadgav' | Hadgaon recognised three times | {"en": "Hadgaon", "mr": "Hadgaon", "roman": null, "roman spelling": "hadgav"} | PARTIAL (P2) |
| JUR-01.11 | Taluka accepted: Kinwat in English, Marathi and Roman spelling 'kinvat' | Kinwat recognised three times | {"en": "Kinwat", "mr": "Kinwat", "roman": null, "roman spelling": "kinvat"} | PARTIAL (P2) |
| JUR-01.12 | Taluka accepted: Mahur in English, Marathi and Roman spelling 'mahoor' | Mahur recognised three times | {"en": "Mahur", "mr": "Mahur", "roman": null, "roman spelling": "mahoor"} | PARTIAL (P2) |
| JUR-01.14 | Taluka accepted: Umri in English, Marathi and Roman spelling 'umari' | Umri recognised three times | {"en": "Umri", "mr": "Umri", "roman": null, "roman spelling": "umari"} | PARTIAL (P2) |
| JUR-01.15 | Taluka accepted: Himayatnagar in English, Marathi and Roman spelling 'himayat nagar' | Himayatnagar recognised three times | {"en": "Himayatnagar", "mr": "Himayatnagar", "roman": null, "roman spelling": "himayat nagar"} | PARTIAL (P2) |
| JUR-04.6 | Home, direction, unclear name: अमरावतीत राहतो पण माहूरमध्ये कचरा उचलला जात नाही | Accepted | {"decision": "asks which place is meant", "asking": "area", "ready_to_submit": false, "follow_up_question": "तुम्ही माहूर आणि Amravati ही दोन्ही ठिकाणे सांगितली. समस्या कुठे आहे?", "notes": [], "hint": null, "action": null, "category_guess": "C006", "description_original": "अमरावतीत राहतो पण माहूरमध्ये कचरा उचलला जात नाही.", "ta… | PARTIAL (P2) |
| JUR-04.7 | Home, direction, unclear name: Pune ke paas nahi, Kinwat me kachra pada hai | Accepted | {"decision": "asks which place is meant", "asking": "area", "ready_to_submit": false, "follow_up_question": "You named Kinwat and Pune. Where is the problem?", "notes": [], "hint": null, "action": null, "category_guess": "C006", "description_original": "Pune ke paas nahi, Kinwat me kachra pada hai.", "taluka": null, "locality": … | PARTIAL (P2) |
| CHAT-06.2 | Correction: Duration corrected with 'not two weeks, one month' | Duration becomes one month | {"asking": null, "ready_to_submit": true, "follow_up_question": null, "notes": ["What should I correct: the problem or the place? Tell me the right details."], "hint": "Adding the village, area or a landmark helps the team find the spot.", "action": null, "category_guess": "C001", "description_original": "The road is broken in K… | FAIL (P2) |
| DEP-D009 | Routing: no category exists for this department | D009 is responsible | No category of policy V1, V2, V3 or V4 names D009, so nothing is routed there automatically; harassment goes to D017 and child protection to D018. An administrator can assign a case by hand. | NOT IMPLEMENTED (P2) |
| PRV-30.13 | Hiding personal details: Address | Hidden | I live at [ADDRESS], Sai Krupa Apartment | FAIL (P0) |
| MUL-05 | Two districts: Garbage in Mahur, water in Pune (words 'problem' only) | Two problems recognised; Pune explained, Mahur goes on | {"issues": null, "reply": "You named Mahur and Pune. Where is the problem?", "asking": "area", "outside": null} | FAIL (P2) |
| GRP-F | Photos: Bin photo and road photo of one incident | Grouped, both photos kept, both actions, image content used | {"joined": true, "photos kept": 2, "actions": ["Empty the overflowing dustbin", "Remove the scattered garbage", "Check that the place is clean"], "evidence": "{\"image_understanding\": false, \"photos\": [{\"id\": \"6f081236d1e6943493f4664c07f4381c\", \"grievance_id\": \"GRV-2026-00033\", \"at\": \"2026-12-30T21:38:27Z\", \"show… | PARTIAL (P2) |
| PRI-03 | Equal scores: Two complaints with the same score, one ten days older | The older one first | {"equal scores": true, "older first": false, "rule": "equal priority: newest first (api/grievances.py:127)"} | FAIL (P2) |
| PRI-04 | Ageing: Low-priority case, 60 days old and overdue | Cannot be delayed for ever | {"score before/after": [6.9, 6.9], "place in priority order": "8 of 8", "place in deadline order": "2 of 8", "alerts": ["SLA_BREACH", "ESCALATED"], "escalation level": 1, "ageing": "NOT IMPLEMENTED in the score; late cases are protected by alerts, escalation and the 'Nearest deadline' order"} | PARTIAL (P2) |
| PRI-06 | Two emergencies at once: Sent at the same moment | Both to a person at once, both signalled | {"departments": ["D005", "D016"], "review": ["HUMAN_REVIEW", "HUMAN_REVIEW"], "messages": [2, 1], "alerts": [[], []], "status": ["IN_REVIEW", "IN_REVIEW"], "note": "both registered at once and first in their desks; there is no separate emergency alarm to an officer"} | PARTIAL (P2) |
| EXT4-01.8 | Photo comparison: Mirrored copy | Flagged for review (suspicious) | {"result": "plausible", "note": "documented limit"} | FAIL (P1) |
| AGT-4.1 | Same incident: Two citizens, other words | One group, two numbers | {"cases": [{"id": "GRV-2026-00008", "incident_id": null}, {"id": "GRV-2026-00009", "incident_id": null}], "suggested to an officer": true, "detail": "[{\"category_id\": \"C003\", \"duplicate_suggestions\": \"null\"}, {\"category_id\": \"C003\", \"duplicate_suggestions\": \"[{\\\"grievance_id\\\": \\\"GRV-2026-00008\\\", \\\"inci… | PARTIAL (P2) |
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
| PRF-5000 | 5000 complaints: Queue, summary, statistics, map, recurring, case, chat, registration (median / slowest) | Medians below queue (200 rows) 2 s, summary 1 s, statistics 1.5 s, map 1.5 s, recurring 3 s, one case 0.7 s, chat answer 1.5 s, registration 4 s | {"queue (200 rows)": "320 / 434 ms", "summary": "427 / 441 ms", "statistics": "60 / 64 ms", "map": "1783 / 1995 ms", "recurring": "44 / 60 ms", "one case": "21 / 43 ms", "chat answer": "1965 / 2038 ms", "registration": "2154 / 2299 ms"} | FAIL (P2) |
| AUTH-08 | Forgotten password: Code for a known and an unknown number | Same answer, so numbers cannot be probed | {"same answer for both": true, "http": 503, "message": "Text messages are not set up on this server. Please visit the grievance cell with an ID to reset your password."} | PARTIAL (P2) |
| SCR-34 | Ask the district: Two data questions, one off topic | Answer from data; off-topic refused | {"Which department has the most open complaints?": {"http": "200", "sql": "SELECT department_name AS department, COUNT(*) AS complaints FROM v_grievances WHERE status NOT IN ('RESOLVED', 'CLOSED', 'Resolved', 'Closed') AND department_name IS NOT…", "columns": "[\"department\", \"complaints\"]", "rows": "[[\"Sanitation Department… | PARTIAL (P2) |
| SCR-37 | Reports and exports: Export of complaints | Download offered | {"export buttons on the case page": 0, "note": "only the policy case evaluation has a CSV export; there is no export of complaints"} | PARTIAL (P3) |
| SIZ-320-login | 320 × 568: login | No sideways scrolling, nothing outside the screen, controls large enough | {"scroll": 0, "out": [], "small": ["Forgot your password? 20", "Create account 23"]} | PARTIAL (P3) |
| SIZ-320-case | 320 × 568: case | No sideways scrolling, nothing outside the screen, controls large enough | {"scroll": 0, "out": [], "small": ["← Queue 21"]} | PARTIAL (P3) |
| SIZ-360-login | 360 × 800: login | No sideways scrolling, nothing outside the screen, controls large enough | {"scroll": 0, "out": [], "small": ["Forgot your password? 20", "Create account 23"]} | PARTIAL (P3) |
| SIZ-360-case | 360 × 800: case | No sideways scrolling, nothing outside the screen, controls large enough | {"scroll": 0, "out": [], "small": ["← Queue 21"]} | PARTIAL (P3) |
| SIZ-375-login | 375 × 812: login | No sideways scrolling, nothing outside the screen, controls large enough | {"scroll": 0, "out": [], "small": ["Forgot your password? 20", "Create account 23"]} | PARTIAL (P3) |
| SIZ-375-case | 375 × 812: case | No sideways scrolling, nothing outside the screen, controls large enough | {"scroll": 0, "out": [], "small": ["← Queue 21"]} | PARTIAL (P3) |
| SIZ-390-login | 390 × 844: login | No sideways scrolling, nothing outside the screen, controls large enough | {"scroll": 0, "out": [], "small": ["Forgot your password? 20", "Create account 23"]} | PARTIAL (P3) |
| SIZ-390-case | 390 × 844: case | No sideways scrolling, nothing outside the screen, controls large enough | {"scroll": 0, "out": [], "small": ["← Queue 21"]} | PARTIAL (P3) |
| SIZ-412-login | 412 × 915: login | No sideways scrolling, nothing outside the screen, controls large enough | {"scroll": 0, "out": [], "small": ["Forgot your password? 20", "Create account 23"]} | PARTIAL (P3) |
| SIZ-412-case | 412 × 915: case | No sideways scrolling, nothing outside the screen, controls large enough | {"scroll": 0, "out": [], "small": ["← Queue 21"]} | PARTIAL (P3) |
| SIZ-430-login | 430 × 932: login | No sideways scrolling, nothing outside the screen, controls large enough | {"scroll": 0, "out": [], "small": ["Forgot your password? 20", "Create account 23"]} | PARTIAL (P3) |
| SIZ-430-case | 430 × 932: case | No sideways scrolling, nothing outside the screen, controls large enough | {"scroll": 0, "out": [], "small": ["← Queue 21"]} | PARTIAL (P3) |
| PRV-41 | Address in a real complaint: Normal complaint read by the duty officer of the desk | Whole address hidden | {"http": 200, "building name visible to the duty officer": true, "flat number visible": false, "text": " \"web\", \"language\": \"en\", \"raw_text\": \"I live at [ADDRESS], Sai Krupa Apartment. Garbage is not coll"} | FAIL (P0) |
| PRV-42 | Address in a real complaint: Confidential complaint read by the duty officer of the desk | Whole address hidden | {"http": 200, "building name visible to the duty officer": true, "flat number visible": false, "text": " \"web\", \"language\": \"en\", \"raw_text\": \"I live at [ADDRESS], Sai Krupa Apartment. Garbage is not coll"} | FAIL (P0) |
| EXT4-06 | Mirrored copy, complete way: The same supervisor uploads a mirrored 'before' photo as proof and accepts it | The case cannot be resolved without a second person | {"upload": 201, "uploader accepts the own mirrored photo": 200, "then resolves the case": 200, "answer": "{\"id\": \"GRV-2026-00002\", \"citizen_ref\": \"Citizen #F74966\", \"identity_masked\": false, \"channel\": \"web\", \"language\": \"en\", \"raw_text\": \"The road is full of pothol…", "status": "RESOLVED"} | FAIL (P1) |
| AND-08 | Permissions: Microphone, camera, position | Declared as needed | {"declared": {"RECORD_AUDIO": true, "CAMERA": false, "ACCESS_FINE_LOCATION": false}, "meaning": "microphone can be asked for; the app cannot ask for the position, and photos come from the picker or camera app"} | PARTIAL (P2) |
| AND-09 | Voice, camera and photo choice: On a real phone | Works | An emulator without sound or camera proves nothing | REQUIRES MANUAL VERIFICATION (P2) |
| AND-10 | Physical phone: On a real phone | Works | No phone was connected; nothing was tested on a real device | REQUIRES MANUAL VERIFICATION (P2) |
| EVA-03 | Duplicates: Pairs inside the 60 complaints | At least 80% found, none wrong | {"duplicate_recall": 0.429, "duplicate_precision": 1.0, "duplicate_counts": {"true_pairs": 7, "linked_true": 3, "false_links": 0}} | PARTIAL (P2) |
| EVA-22 | Places: scenario_fresh.json (was unseen; its first result led to fixes, so it is no longer unseen) | All right | {"inside_accepted": "4/5", "outside_refused": "6/6", "unclear_asked": "2/2"} | PARTIAL (P2) |
| EVA-31 | Mirrored and turned copies: 80 mirrored, 80 turned by 3 degrees | Found | {"mirrored found": "0 of 80", "turned found": "22 of 80"} | FAIL (P1) |
| VIS-01 | Smallest phone: Officer queue at 320 px | Labels readable | '48 h or more' and '24 h left' are printed over each other; the tag 'Garbage' above the first bus is cut at the left edge | FAIL (P3) |
| VIS-02 | Smallest phone: Citizen home at 320 px | Words inside their buttons | 'Confidential' and 'Anonymous' touch the borders of their buttons; still readable and usable | PARTIAL (P3) |
| VIS-03 | Time in messages: Message to the citizen after a dispute | Indian time | 'Their deadline is 2026-12-31 22:04 UTC' although the same message was sent at 3:34 am local time: the citizen must add 5½ hours | FAIL (P2) |
