# PRATISAAD (प्रतिसाद)

**Not just heard. Answered.** · प्रत्येक तक्रारीला प्रतिसाद.

**Team:** TEAM ASTRA · **Event:** HackFusion 4.0, Agentic AI for Intelligent Grievance Redressal

PRATISAAD is an AI-assisted grievance system for Nanded district. Citizens report a problem by voice, text or photo in Marathi, Hindi or English, and follow it until they confirm that it is solved.

![Citizen tracking page](03_Demo/Screenshots/06_complaint_tracking.png)

**Contents:** [Problem](#problem) · [Solution](#solution) · [Key features](#key-features) · [Seven extensions](#the-seven-extensions) · [Technology](#technology) · [Architecture](#architecture) · [Setup](#setup) · [Environment variables](#environment-variables) · [Test results](#test-results) · [Limitations](#limitations-and-simulated-integrations) · [Documentation](#documentation)

## Problem

Citizens file complaints and then wait without knowing what is happening. Officers read unstructured text in three languages, the same incident is reported many times, and sensitive cases need special care. In the supplied history of 800 cases, 324 of the 496 resolved cases with a date (65.3%) missed their deadline.

## Solution

Eight agents turn a complaint into a clear case, find similar cases, suggest the department and follow the work. **Fixed policy rules, not the AI, decide what may happen automatically.** Sensitive or uncertain cases always go to an officer. Only the citizen can close a complaint, and "Not fixed" reopens it.

## Key features

- **Guided conversation:** asks only for what is missing and registers nothing until the citizen confirms the ticket.
- **Several problems in one message:** kept together, split into linked tasks, or registered separately.
- **Private reporting:** normal, confidential, or anonymous with a private tracking code.
- **Department desks:** 20 departments with duty officer, supervisor and senior officer; each account sees only its own work.
- **Incident grouping:** links reports of the same incident, while every citizen keeps their own complaint number.
- **Explanations:** a "Why?" card shows the confidence, the rule applied and similar past cases.
- **Early warnings:** deadlines, risk of delay and recurring problems.
- **Audit ledger:** a hash-chained log that separates AI from human actions and reveals later changes.
- **Live updates:** citizen and officer pages change without a refresh.
- **Optional location and photo-first reporting:** neither is ever required.

## The seven extensions

| # | Extension | What it does | Where to see it |
|---|---|---|---|
| 1 | Live policy and schema changes | Activates V2, V3 and V4 without a restart. A faulty file is refused completely and the old version stays | `/officer/policy` |
| 2 | Hostile input and prompt injection | Treats outside text as data, removes and logs orders inside a complaint, and checks every action on the server | `/officer/security`, `/officer/kavach` |
| 3 | Department dependencies and hand-off loops | Linked tasks with owner, deadline and order. Repeated hand-offs stop and alert a senior officer | `/officer/tasks` |
| 4 | Field verification and anti-spoofing | Checks before and after photos for reuse, cropping, place and time. Doubtful evidence goes to a person | Case page, "Photo evidence" |
| 5 | Silent citizens and poor connectivity | Saves drafts, sends exactly once after reconnection, and reminds. Silence never counts as consent | `/citizen` with the network off |
| 6 | Recurring hotspots and possible causes | Separates many reports of one incident from an incident that returns. A cause is shown only as a possibility | `/officer/recurring` |
| 7 | Reopening and escalation | A dispute or missed deadline goes to duty officer, supervisor, then senior officer, with full history | Case page, "Responsibility and history" |

Steps to try each one: [Installation guide, step 5](06_Setup_Instructions/Installation_Guide.md#5-try-the-seven-extensions).

## Technology

| Part | Used |
|---|---|
| Website | Next.js 16, React 19, TypeScript, Tailwind CSS 4, Leaflet |
| Backend | Python 3.11, FastAPI, SQLAlchemy, SQLite, APScheduler |
| Agents | LangGraph; Google Gemini (optional), with an offline rule engine |
| Delay forecast | scikit-learn |
| Tracing | Langfuse (optional) |
| Android | Capacitor wrapper around the website |
| Tests | pytest, Playwright |

## Architecture

![Architecture](02_Documentation/Architecture_Diagram.png)

1. The **intake agent** hides recognised personal data, checks that the place is in Nanded and asks for missing details. The citizen confirms.
2. The **memory**, **classifier** and **duplicate agents** find similar past cases, the category and other reports of the same incident.
3. The **policy gate** applies the active policy: `AUTO_ROUTE` for routine, certain cases, `HUMAN_REVIEW` for all others.
4. The **action agent** or an officer assigns the work.
5. The **SLA watcher** checks deadlines every five minutes, and the **dispute agent** reopens cases the citizen does not accept.

## Setup

You need Python 3.11 or newer and Node.js 20.9 or newer. No API key is required. These commands are for Windows PowerShell; Linux and macOS are covered in the [installation guide](06_Setup_Instructions/Installation_Guide.md).

**Backend**

```powershell
cd 01_Source_Code\Backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

The first start creates the database and loads the supplied data.

**Website**, in a second terminal

```powershell
cd 01_Source_Code\Frontend
npm install
npm run dev
```

Open <http://localhost:3000>. The API is described at <http://localhost:8000/docs>.

No passwords are included. The installation guide explains how to [create officer and administrator accounts](06_Setup_Instructions/Installation_Guide.md#3-officer-and-administrator-accounts).

## Environment variables

Settings go in `01_Source_Code/Backend/.env`, copied from `.env.example`, which holds placeholders only. Never commit `.env`.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Database address; SQLite by default |
| `AUTH_SECRET`, `CITIZEN_REF_SALT`, `IDENTITY_KEY` | Long random values for sessions, masked citizen references and encrypted identities |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH` | Administrator sign-in; only a hash is stored |
| `CORS_ORIGINS` | Website addresses allowed to call the backend |
| `GOOGLE_API_KEY` | Optional: Gemini |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | Optional: tracing |
| `SMTP_*`, `TWILIO_*` | Optional: email, SMS and WhatsApp |
| `WEBHOOK_URL`, `WEBHOOK_URLS`, `WEBHOOK_SECRET` | Optional: department webhooks |
| `NEXT_PUBLIC_API_URL` | Website setting: backend address, `http://localhost:8000` by default |

All settings: [Environment_Configuration.md](06_Setup_Instructions/Environment_Configuration.md).

## Test results

| Test | Result |
|---|---|
| Automated backend tests, 31 December 2026 | 1,131 passed, 0 failed |
| Automated browser tests, 31 December 2026 | 134 passed, 1 failed. The failed test hit a 5-second limit under load and passed 3 of 3 times when run alone |
| Separate cases in the running application | 600 listed, 587 carried out: 539 passed, 36 partly passed, 12 failed |

The separate cases were run before photo-first reporting was added. Unless stated otherwise, tests used offline rules, temporary databases and invented data.

| AI measurement | Result |
|---|---|
| 60 written complaints, live Gemini, 1 December 2026 | Category right in 100% of filed complaints; every sensitive case sent to a person; 4 of 7 duplicate pairs found |
| The same 60, offline rules, 31 December 2026 | Category right in 92.6% of 54 filed complaints; every sensitive case sent to a person; 3 of 7 duplicate pairs found |
| Photo recognition, live Gemini, 31 December 2026 | Six drawings only: 2 of 3 problems named correctly, no problem invented on the other 3 |

Every extension case and every case that did not pass is listed in [Test_Cases.pdf](04_Test_Cases/Test_Cases.pdf).

## Limitations and simulated integrations

**Needs external credentials**

- **Email, SMS, WhatsApp and department webhooks:** recorded and labelled **SIMULATED** until configured. Real delivery has not been tested.
- **Gemini:** without a key, offline rules are used, and photo recognition and server transcription are off.
- **Langfuse:** without keys there are no external traces; the audit ledger still works.

**Known gaps**

- A building name in an address can stay visible to officers, also in confidential complaints.
- A mirrored copy of a "before" photo is not detected, and a supervisor could accept their own upload. The citizen must still confirm the repair.
- Photo-first reporting has not been measured with real photographs.
- The detector for hostile text missed about 40% of newly written attack sentences. Server permissions still stop the actions themselves.
- Women and Child Development (D009) has no category in the supplied policy file, so its cases are assigned by hand.
- The delay forecast is weak (AUC 0.625) and is only a hint for sorting.
- The Android app was tested on an emulator, not on a physical phone.

The project is ready for a demonstration, not for public use. It uses the synthetic HackFusion dataset, not real citizen data.

## Documentation

| Document | Content |
|---|---|
| [02_Documentation/README.md](02_Documentation/README.md) | Detailed project documentation with the code and test file for each extension |
| [Project_Overview.pdf](02_Documentation/Project_Overview.pdf) | Three-page overview |
| [Architecture_Diagram.png](02_Documentation/Architecture_Diagram.png) | Architecture |
| [Installation_Guide.md](06_Setup_Instructions/Installation_Guide.md) | Installation, accounts, tests, help with problems |
| [Test_Cases.pdf](04_Test_Cases/Test_Cases.pdf) | Test cases and results |
| [Screenshots](03_Demo/Screenshots) | Screens of the running application |
| [Full technical README](01_Source_Code/Other_Files/Reports/FULL_TECHNICAL_README.md) | Development notes in depth |
