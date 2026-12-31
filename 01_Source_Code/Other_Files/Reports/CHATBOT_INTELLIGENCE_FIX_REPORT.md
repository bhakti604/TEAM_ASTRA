# PRATISAAD: Chatbot Intelligence Fix Report

**Date:** 30 December 2026 · **Scope:** the complaint chat (backend conversation, server checks, chat screen). Local only: nothing committed, pushed or deployed. No policy version was activated and no existing complaint was changed.

## 1. Exact root cause

The chat had no conversation. It was a one-question form.

| Question | Finding |
|---|---|
| Why default replies? | The intake code had one fixed question ("Which taluka and village or area is this in?") and asked nothing else |
| Why was "sfKsjflksjf" accepted? | No code checked whether an answer meant anything or answered the question |
| Why was every reply added to the description? | The answer was joined to the first message and the whole text was read again |
| Why did incomplete complaints reach the ticket? | "Ready" only meant "no question is open", and the question was removed after the first answer |
| Was there a maximum number of questions? | Yes, one. It was hard-coded in `run_intake` |
| Was context kept? | Only the joined text. Nothing recorded what had been asked or was still missing |
| Did frontend and backend agree? | Yes, but on the wrong rule. `/submit` did not check the complaint again, so a direct request could also register nonsense |
| Why "High" urgency? | The word "electric" alone was enough |

A Gemini key alone would not have fixed this. The one-question limit and the missing checks were in the code around the model.

## 2. Was Gemini active before?

No. `GOOGLE_API_KEY` in `backend/.env` is empty, so the app was using its offline keyword rules. The health check said so, but the chat did not make it visible.

## 3. Is Gemini working now?

**Not tested live, because there is still no key.** The Gemini path is written, and it is tested with a stand-in for the model (good answers, bad answers and six kinds of failure). No small live evaluation was possible.

## 4. Changes to the Intake Agent

Each message now goes through these steps (`backend/app/agents/dialogue.py`):

1. **Read** (rules, always): what kind of message is it, and what does it contain?
2. **Understand** (Gemini, when a key is set): meaning, details, and the wording of the next question.
3. **Remember:** only valid details are merged into the draft.
4. **Decide** (code only): what is still missing, or is it ready?

Gemini cannot make a complaint ready. A place or duration it returns counts only if the citizen really said it, and a question it writes is replaced if it is in the wrong language or contains links or numbers.

## 5. Conversation state

The state (`Talk`) is stored inside the saved draft, so no database migration was needed. It holds the topic, problem, details, taluka, area, landmark, duration, danger answer, the open question, the number of unclear replies and the language. The citizen's accepted messages are kept apart from the clean description. Refused text is stored in neither. Drafts saved by the old version are read again under the new rules when they are opened or sent.

## 6. Detecting meaningless text

`backend/app/services/understand.py` refuses text that cannot be a word: keyboard runs, repeated letters, impossible letter combinations, symbols. The known vocabulary comes from the 800 past complaints. An unfamiliar but pronounceable word is never called meaningless. None of the 800 past complaints is refused.

## 7. Checking answers in context

- "Three days" to a place question is saved as the duration, and the place is asked again.
- "I like cricket" is not added, and the question stays open.
- "Sorry, I meant Vazirabad" replaces the old area, and also drops the landmark that belonged to it.
- An unknown village is accepted, and only its taluka is asked.
- Real words that may not be a place are confirmed: "Is ... the name of the place?"

## 8. Choosing the next question

One question at a time, in this order: what exactly is wrong, whether anyone is in danger (hazards only), then the place. Whatever is already known is skipped. The choices fit the topic (wire, power, streetlight, water, pipe, drain, garbage, road), other categories get an open question, and categories added by a policy update are recognised by name. A person at risk is asked nothing and goes to a trained officer. A landmark or duration given in the chat is not asked again by the policy questions.

**The same check runs twice:** before the ticket and again in `/submit`. An edited, resumed, offline or hand-made request that is incomplete gets the next question instead of a complaint number. A complaint is never rejected.

## 9. Offline mode

The same conversation, checks and refusals work without Gemini, and take over when Gemini fails (quota, time-out, overload, bad output, network, invalid key). For developers, `/api/health` shows which engine answered the last message. The log and audit trail record the engine, message type, missing fields, next step, failure type and time, without the citizen's words.

## 10. Files

| Area | Files |
|---|---|
| New | `backend/app/agents/dialogue.py`, `backend/app/services/understand.py`, `backend/app/services/talk_text.py`, `backend/tests/test_conversation.py`, `e2e/test_conversation.py` |
| Backend | `app/api/intake.py`, `app/main.py`, `app/agents/intake.py`, `policy_gate.py`, `graph.py`, `app/services/offline_ai.py`, `geo.py`, `llm.py`, `safety_terms.py`, `eval/run_eval.py` |
| Frontend | `components/citizen/ChatApp.tsx`, `cards.tsx`, `SafeMode.tsx`, `lib/api.ts`, `lib/i18n.ts`, `lib/officer-words.ts` |
| Existing tests, input text only | `test_agents.py`, `test_ext2_adversarial.py`, `e2e/test_scenarios.py` |

The three existing tests used vague text ("Issue near the market") or a landmark that is now remembered. What they check did not change.

**Chat screen:** tappable answers, place suggestions while typing, corrections below the ticket, "Start a new one", "Cancel this complaint" (asks first), and a 112 button in an emergency. An outdated ticket disappears, so it cannot be sent by mistake.

**Also added:**
- **Gate rule R14:** a complaint the chat could not fully understand goes to an officer.
- **Domestic violence:** sentences such as "मेरे पति मुझे मारते हैं" were not recognised as sensitive before. They now go to the protected route.

## 11. Test results

| Check | Result |
|---|---|
| Conversation tests, including the reported bug | 202 passed |
| All other backend tests (eight agents, seven extensions) | 336 passed |
| Browser tests, including the reported conversation on desktop and phone | 68 passed |
| Type check, lint, production build | clean |
| 60 evaluation complaints, offline | category accuracy 92.7% (unchanged), wrong automatic routes 0 |

In the evaluation, 55 of the 60 were filed. The other five are its deliberate nonsense cases ("test", "????", "hello sir", "पाणी", "मदत करा"), which now get a question.

## 12. Before and after

| Citizen | Before | Now |
|---|---|---|
| electric wire problem | Which taluka and village or area is this in? | Could you tell me what is wrong with the electric wire? For example: broken wire, hanging low, sparking. |
| sfKsjflksjf | **Ticket:** "electric wire problem sfKsjflksjf", High | I couldn't understand that. (the question is asked again, with choices) |
| It is hanging low. | | Please stay away from the wire ... Is anyone in immediate danger right now? |
| No | | Where is the wire? Please tell me the village or area, or a nearby landmark. |
| Near government school, Itwara, Nanded. | | **Ticket:** "An electric wire is hanging low near the government school in Itwara, Nanded." |

| First message, then reply | Before | Now |
|---|---|---|
| The road is damaged, then "I like cricket" | Ticket containing both | "I can help you report this problem." and the place question again |
| What is the capital of India? | Treated as a complaint | Explains what it can help with; nothing is saved |

Screenshots: `docs/screenshots/chat-1-clarify-mobile.png`, `chat-2-ticket-mobile.png`, `chat-3-emergency-desktop.png`.

## 13. Configuration still needed

Put a Gemini key in `backend/.env` as `GOOGLE_API_KEY` and restart the backend. `/api/health` must then show a Gemini model under `ai`, and `"engine": "gemini"` under `ai_last_message` after a chat message.

## 14. Known limitations

- **Offline understanding is limited to known words and patterns.** Unusual wording gets an extra question or goes to an officer. Gemini should do better, but that is not measured.
- **A made-up word that sounds like a village name is accepted** as an area, once the citizen names its taluka. The app has no complete village list.
- **A taluka alone is enough to file.** The ticket then suggests adding the area.
- **Offline, English descriptions of Marathi and Hindi complaints are keywords,** not translations. The original words are always kept.
- **Not tested:** real speech, and real citizens using the chat.

## Follow-up: "No connection" and the repeated question

**Cause.** The backend was not running when the message appeared, and the screen called every failed request "No connection" (a stopped server, a crash, an unreadable reply, even an error in the page). A picture such as "Garbage" was answered by the screen itself with the same sentence every time, without asking the server.

| Area | Now |
|---|---|
| Errors (`frontend/lib/api.ts`, `ChatApp.tsx`) | No internet, server not answering, time-out, too many messages, not accepted, signed out, server error, unreadable reply and page error each have their own message |
| Waiting list (`frontend/lib/outbox.ts`) | Only the first three and a temporarily unavailable service are queued. A refused item stays visible but is not repeated by itself. Each item can be removed after a second tap. The same waiting text is kept once. Keys are unchanged, so nothing is registered twice |
| Conversation (`dialogue.py`, `talk_text.py`) | A picture is sent to the server and remembered. Saying the same word again gets a different, more helpful question. "How long has this been going on?" is asked when the chat had to ask for the details; it is optional |
| Server (`backend/app/main.py`) | A crash returns readable JSON with CORS headers. `http://127.0.0.1:3000` works as well as `localhost`. `/api/health` shows `mode`: `gemini`, `offline_rules` or `degraded` |
| Start (`scripts/dev.ps1`) | Waits for both servers and says in red when one did not start |

Tests: `e2e/test_connection.py` and the new cases in `backend/tests/test_conversation.py`.
