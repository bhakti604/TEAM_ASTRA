# PRATISAAD (प्रतिसाद)

**Not just heard. Answered.** · प्रत्येक तक्रारीला प्रतिसाद.

**Team:** TEAM ASTRA · **Event:** HackFusion 4.0, Agentic AI for Intelligent Grievance Redressal

PRATISAAD is a grievance system for Nanded district. A citizen reports a problem by voice, text or photo in Marathi, Hindi or English. Eight agents turn it into a clear case, check the rules, find similar cases, choose the department and follow it until the citizen confirms the repair. **Fixed rules, not the AI, decide what may happen automatically. Sensitive or uncertain cases always go to a person.**

![Architecture](Architecture_Diagram.png)

## Main features

- **Conversation:** asks only for what is missing, refuses meaningless answers, and registers nothing until the citizen confirms the ticket.
- **Several problems in one message:** kept as one complaint, linked tasks or separate complaints. A private matter is kept apart.
- **Private reporting:** normal, confidential or anonymous with a private tracking code.
- **Department desks:** 20 departments with duty officer, supervisor and senior officer. Each account sees only its own work.
- **Grouping:** reports of one incident are linked by place, time, meaning, cause and photos. Every citizen keeps their own number.
- **Explanations:** a "Why?" card with the confidence, the rule applied and similar past cases.
- **Early warnings:** deadlines, risk of delay and recurring problems.
- **Audit ledger:** a hash-chained log that shows later changes and separates AI from human actions.
- **Live updates:** citizen and officer pages change without a refresh.
- **Optional location and photo-first reporting:** never required.

## The seven extensions

| # | Extension | Where to see it | Main code (`01_Source_Code/Backend/app`) | Tests (`Backend/tests`) |
|---|---|---|---|---|
| 1 | Live policy and schema changes, V2 to V4 | `/officer/policy` | `services/policy.py`, `services/policy_pack.py` | `test_ext1_policy.py` |
| 2 | Hostile input and prompt injection | `/officer/security`, `/officer/kavach` | `services/injection.py`, `untrusted.py`, `authorize.py` | `test_ext2_adversarial.py`, `test_phase2_security.py` |
| 3 | Department dependencies and hand-off loops | `/officer/tasks` | `services/tasks.py` | `test_ext3_tasks.py` |
| 4 | Field verification and anti-spoofing | Case page, "Photo evidence" | `services/evidence.py` | `test_ext4_evidence.py` |
| 5 | Silent citizens and poor connectivity | `/citizen` with the network off | `services/reminders.py`, website `lib/outbox.ts` | `test_ext5_reliability.py` |
| 6 | Recurring hotspots and possible causes | `/officer/recurring` | `services/hotspots.py` | `test_ext6_hotspots.py` |
| 7 | Reopening and escalation | Case page, "Responsibility and history" | `services/escalation.py`, `agents/dispute.py` | `test_ext7_escalation.py` |

How to try each one: [Installation guide, step 5](../06_Setup_Instructions/Installation_Guide.md). Results: [Test_Cases.pdf](../04_Test_Cases/Test_Cases.pdf).

## Technology

| Part | Used |
|---|---|
| Website | Next.js 16, React 19, TypeScript, Tailwind CSS 4, Leaflet |
| Backend | Python 3.11, FastAPI, SQLAlchemy, SQLite, APScheduler |
| Agents | LangGraph; Google Gemini (optional) with an offline rule engine |
| Similar cases | Embeddings compared in memory; 800 past cases need no vector database |
| Delay forecast | scikit-learn logistic regression |
| Tracing | Langfuse (optional) |
| Android | Capacitor wrapper around the website |
| Tests | pytest, Playwright |

## Start it

1. In `01_Source_Code/Backend`: create a virtual environment, install `requirements.txt`, copy `.env.example` to `.env`, and run `python -m uvicorn app.main:app --port 8000` with that environment.
2. In `01_Source_Code/Frontend`: `npm install`, then `npm run dev`.
3. Open <http://localhost:3000>.

Full steps: [Installation_Guide.md](../06_Setup_Instructions/Installation_Guide.md). Settings: [Environment_Configuration.md](../06_Setup_Instructions/Environment_Configuration.md).

## Needs external credentials

The code is there, but these do nothing outside the app until someone adds keys:

- **Gemini:** better language understanding, server transcription and photo recognition. Without it the offline rules work, and photo recognition is off.
- **Email, SMS and WhatsApp:** messages are stored and labelled **SIMULATED**. Password reset by SMS needs this too.
- **Department webhooks:** recorded as **SIMULATED** until an address is set.
- **Langfuse:** traces outside the app.

## Incomplete or limited

- **Building names can stay visible:** in an address such as "Flat 12, Sai Krupa Apartment", the flat number is hidden but the building name is not, also in confidential complaints.
- **Mirrored photos:** a mirrored copy of the "before" photo is not recognised, and a supervisor could accept their own upload. The citizen must still confirm the repair.
- **Photo-first reporting is new:** it was tested with scripted model answers and with six drawings on real Gemini, not yet with real photographs.
- **Women and Child Development (D009)** has no category in the supplied policy file. Its complaints are assigned by hand.
- **Delay forecast is weak** (AUC 0.625 on the supplied data). It is a hint for sorting.
- **Hostile text:** the detector missed about 40% of newly written attack sentences. Server permissions still stop the action itself.
- **Not tested:** a physical phone (Android emulator only), real message delivery, and use by real citizens.
- **Not ready for public use:** it needs a permanent database and the first two points fixed.

The data is the synthetic HackFusion dataset, not real citizens.

## Folders

| Folder | Content |
|---|---|
| `01_Source_Code/Frontend` | Website |
| `01_Source_Code/Backend` | API, agents, rules, tests, evaluation |
| `01_Source_Code/Database` | Schema, migration code, supplied data |
| `01_Source_Code/Other_Files` | Android wrapper, browser tests, scripts, detailed reports |
| `02_Documentation` | This file, project overview, architecture |
| `03_Demo` | Screenshots |
| `04_Test_Cases` | Test cases and sample data |
| `05_Presentation` | Presentation |
| `06_Setup_Instructions` | Installation, requirements, settings |

More detail: [full technical README](../01_Source_Code/Other_Files/Reports/FULL_TECHNICAL_README.md).
