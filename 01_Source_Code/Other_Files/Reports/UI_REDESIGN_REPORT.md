# PRATISAAD: UI Redesign Report

**Date:** 30 December 2026 · **Scope:** this computer only. Nothing was committed, pushed or deployed.

**Idea:** every complaint is a journey, shown as a red State Transport bus on a road. The bus moves only when the server's status changes.

## 1. What was built

| Deliverable | Result |
|---|---|
| Citizen app | Language choice, sign-in, home with the voice bus and six pictures, red listening screen, chat, yellow ticket, registration, winding road, "Is the problem fixed?", safe screen, My complaints with filters |
| Desktop website | Landing page, side navigation with voice and pictures, road beside the details |
| Officer desk | Deadline road with one bus per case or group, queue table, "Why?" panel with the usual actions, groups, alerts. All other tools are under **All tools** |
| Administration screens | Same colours, type, buttons and empty states. No function was removed |
| Installable web app | Manifest, icons, and a service worker that keeps only the empty public pages |
| Android | Capacitor 8 project in `mobile/`. A **debug** APK was built and opened in an Android emulator |
| Design system | Colour, type, radius and animation tokens in `frontend/app/globals.css`; shared parts in `components/common/ui.tsx` and `components/officer/ui.tsx` |
| Drawings | Original SVG components in `components/illustrations/` and `components/journey/` |
| Languages | All new citizen texts in Marathi, Hindi and English (`lib/i18n.ts`, `lib/site-i18n.ts`). The officer desk is in English, as before |
| Screenshots | 49 pictures in `docs/screenshots/`, including the six required sizes |

## 2. How a status becomes a place on the road

| Server status | Bus |
|---|---|
| SUBMITTED | Stop 1, Registered |
| IN_REVIEW | Stays at the last stop reached, with the server's own words under it |
| ASSIGNED | Stop 2, With the department |
| IN_PROGRESS | Stop 3, Work started |
| RESOLVED | Stop 4, Work done. The citizen is asked if the problem is fixed |
| CLOSED | Stop 5, only after the citizen confirms |
| REOPENED | Goes back to the last stop that still counts, with a red label |

A stop is ticked only if the case history contains it. The same history is always shown as a text list too.

## 3. Test results

**Passed**

| Check | Result |
|---|---|
| Type check, lint, production build | clean |
| Browser tests | 54 passed: 36 earlier tests and 18 new ones in `e2e/test_redesign.py` |
| Backend tests | 336 passed |
| No sideways scrolling on the landing page, citizen home and My complaints, in Marathi and English | 13 widths from 320 to 1920 px |
| Offline opening of the installed web app; no API or officer page in its store | passed |
| Android debug app: opens the site, shows the offline page, "Try again" works | checked by hand in the emulator |

The earlier browser tests were kept. Only button names and the steps to reach a moved page were changed.

**Failed:** none at the end.

**Not tested**
- Real speech, real phones, iPhone and Safari. Voice was tested with a simulated recogniser.
- Screen readers. Labels, keyboard focus and contrast were considered in the design, but there was no formal WCAG 2.2 AA audit.
- Gemini, because no key is set.
- A signed release APK.
- Filing a complaint inside the Android app. Only opening, the offline page and the retry were checked there.

## 4. Differences from the brief

- **Ticket:** it does not show the department or the deadline, because the server decides them only after the complaint is sent. The ticket says so.
- **Officer sign-in link:** it is on the public site again, as this brief asks. The officer pages and data still need a sign-in.
- **One small backend addition:** `GET /api/me/complaints` now also returns `current_deadline`. Without it, a reopened complaint showed its old date in the list. The database did not change.
- **Officer desk "late":** it counts against the original deadline. The current deadline after an escalation is on the case page.
- **Android app:** it opens the running website, because the site needs its Next.js server. It does not work without one.

## 5. Run it

```powershell
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1     # http://localhost:3000
```

Installing the web app needs the production build: `cd frontend`, `npm run build`, `npm start`. For Android, see [mobile/README.md](mobile/README.md).

Tests, from the project folder after `npm run build` in `frontend`:

```powershell
backend\.venv\Scripts\python.exe -m pytest e2e
```

## 6. Remaining work

- Try voice, photos and the Android app on a real phone.
- For a public Android app: an https address, a signing key and a release build.
- Updates written by the server are in the language of the complaint, and still use the WhatsApp wording "Reply 1 / 2".

## 7. Files

**New in `frontend/`**
- `app/manifest.ts`, `public/sw.js`, `public/icons/` (4), `scripts/make_icons.py`
- `components/common/`: `ui`, `Splash`, `AppInstall`
- `components/illustrations/`: `Bus`, `Landscape`, `SafetyShield`, `VoiceWaveform`, `CategoryIcon`
- `components/journey/`: `JourneyRoad`, `DeadlineHighway`
- `components/citizen/`: `CategoryGrid`, `VoiceScreen`, `SafeMode`, `ComplaintJourney`
- `components/officer/`: `DetailPanel`, `DeskPanels`
- `lib/`: `category`, `journey`, `officer-words`, `use-media`, `use-voice`

**Changed in `frontend/`**
- `app/`: `globals.css`, `layout`, `page`, `login/page`, `favicon.ico`
- `components/citizen/`: `ChatApp`, `CitizenGate`, `MyComplaints`, `PhotoBox`, `QuestionsCard`, `cards`
- `components/site/`: `AuthForms`, `Icon`, `LangSwitch`, `SiteChrome`
- `components/officer/`: `AdminLogin`, `Alerts`, `AskDistrict`, `CaseDetail`, `CasePolicy`, `CaseTasks`, `Charts`, `DrillPanel`, `EvalPanel`, `Incidents`, `Kavach`, `Ledger`, `MapPanel`, `MissionControl`, `OfficerShell`, `PolicyPanel`, `Queue`, `TaskBoard`, `ui`
- `lib/`: `api`, `dictation`, `i18n`, `recorder`, `site-i18n`, `storage`

**Removed from `frontend/`:** `components/citizen/MicButton.tsx` (replaced by `use-voice` and `VoiceScreen`) and five unused Next.js starter pictures.

**Elsewhere:** `backend/app/api/auth.py` (one field), `e2e/` (new `test_redesign.py`; changed `conftest.py`, `test_scenarios.py`, `test_extensions.py`), `mobile/` (new), `docs/screenshots/` (new), `README.md`, `frontend/README.md`, `PROJECT_AUDIT_REPORT.md`.

**Backup of the earlier design:** `C:\Users\<you>\.pratisaad\backup\frontend-before-bus-redesign.tgz`
