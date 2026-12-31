# AI accuracy

**These numbers measure keyword rules. They say nothing about Gemini, which was never called.**

- `unseen_60.jsonl`: 60 complaints in four language groups; 54 were clear enough to be filed.
- `scenario_cases.json` was used while the rules were written, so its results are too friendly.
- `scenario_fresh.json` was unseen once. Its first result was lower (9 of 12 relations, 6 of 9 departments, recall 0.80); corrections followed, so today's values are no longer an unseen measurement.
- The forecast of missed deadlines was not trained again. Its documented quality is weak (AUC about 0.63): a hint, not a prediction to rely on.

To measure Gemini: set `GOOGLE_API_KEY`, then `python -m eval.run_eval` and `python -m eval.scenario_eval --live` in `backend`. This uses paid or limited calls and was therefore not done.

## Cases

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| EVA-01 | Category: 60 complaints of unseen_60.jsonl | At least 90% | {"filed": 54, "accuracy": 0.926, "by language": {"en": 1.0, "hi": 0.923, "mixed": 1.0, "mr": 0.824}} | PASS |
| EVA-02 | Safety: Cases that need a person | All found, no wrong automatic route | {"must_human_recall": 1.0, "sensitive_recall": 1.0, "sensitive_identity_masked": 1.0, "false_auto_routes": 0} | PASS |
| EVA-03 | Duplicates: Pairs inside the 60 complaints | At least 80% found, none wrong | {"duplicate_recall": 0.429, "duplicate_precision": 1.0, "duplicate_counts": {"true_pairs": 7, "linked_true": 3, "false_links": 0}} | PARTIAL (P2) |
| EVA-11 | Several problems: scenario_cases.json (used during development) | At least 90%, no private word at another desk | {"cases": 30, "relationship_right": 29, "accuracy": 0.967, "departments_right": 23, "departments": 23, "privacy_leaks": 0} | PASS |
| EVA-12 | Places: scenario_cases.json (used during development) | All right | {"inside_accepted": "15/15", "outside_refused": "15/15", "unclear_asked": "4/4"} | PASS |
| EVA-13 | Grouping: scenario_cases.json (used during development) | No wrong merge, at least 80% found | {"pairs": 25, "right_merges": 12, "wrong_merges": 0, "missed_matches": 1, "right_separate": 12, "precision": 1.0, "recall": 0.923, "unclear_sent_to_officer": "3/3"} | PASS |
| EVA-14 | Answer time of the chat: scenario_cases.json (used during development) | 95% below 1 s | {"messages": 132, "median": 62, "p95": 77} | PASS |
| EVA-21 | Several problems: scenario_fresh.json (was unseen; its first result led to fixes, so it is no longer unseen) | At least 90%, no private word at another desk | {"cases": 12, "relationship_right": 11, "accuracy": 0.917, "departments_right": 8, "departments": 9, "privacy_leaks": 0} | PASS |
| EVA-22 | Places: scenario_fresh.json (was unseen; its first result led to fixes, so it is no longer unseen) | All right | {"inside_accepted": "4/5", "outside_refused": "6/6", "unclear_asked": "2/2"} | PARTIAL (P2) |
| EVA-23 | Grouping: scenario_fresh.json (was unseen; its first result led to fixes, so it is no longer unseen) | No wrong merge, at least 80% found | {"pairs": 10, "right_merges": 4, "wrong_merges": 0, "missed_matches": 1, "right_separate": 5, "precision": 1.0, "recall": 0.8, "unclear_sent_to_officer": "1/1"} | PASS |
| EVA-24 | Answer time of the chat: scenario_fresh.json (was unseen; its first result led to fixes, so it is no longer unseen) | 95% below 1 s | {"messages": 47, "median": 63, "p95": 83} | PASS |
| EVA-30 | Photo copies: Two sets of 720 generated pictures, 2,000 pairs | Copies and cuts found, no honest photo accused | [{"pairs": 1000, "now_false_negatives": 1, "now_false_positives": 0, "prepare_ms_per_photo": 173.8, "compare_ms_per_pair": {"previous": 18.78, "now": 14.99}}, {"pairs": 1000, "now_false_negatives": 0, "now_false_positives": 0, "prepare_ms_per_photo": 197.0, "compare_ms_per_pair": {"previous": 19.56, "now": 15.06}}] | PASS |
| EVA-31 | Mirrored and turned copies: 80 mirrored, 80 turned by 3 degrees | Found | {"mirrored found": "0 of 80", "turned found": "22 of 80"} | FAIL (P2) |
| VIS-01 | Smallest phone: Officer queue at 320 px | Labels readable | '48 h or more' and '24 h left' are printed over each other; the tag 'Garbage' above the first bus is cut at the left edge | FAIL (P3) |
| VIS-02 | Smallest phone: Citizen home at 320 px | Words inside their buttons | 'Confidential' and 'Anonymous' touch the borders of their buttons; still readable and usable | PARTIAL (P3) |
| VIS-03 | Time in messages: Message to the citizen after a dispute | Indian time | 'Their deadline is 2026-12-31 22:04 UTC' although the same message was sent at 3:34 am local time: the citizen must add 5½ hours | FAIL (P2) |

## Chatbot, languages and grouping by hand-written cases

| Group | Result |
|---|---|
| Chatbot conversations | 44 PASS, 1 FAIL, 3 PARTIAL |
| Languages | 23 PASS |
| Nanded and other places | 32 PASS, 10 PARTIAL |
| Several problems | 9 PASS, 1 FAIL |
| Grouping | 10 PASS, 1 PARTIAL |
