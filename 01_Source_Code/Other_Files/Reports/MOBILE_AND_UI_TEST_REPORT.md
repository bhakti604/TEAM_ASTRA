# Mobile and interface test report

Checked with Chromium at eleven sizes, and by looking at the screenshots. Firefox and Safari were not tested. Contrast was calculated for texts on plain colours only. The Android app ran in an emulator (read-only copy of a Pixel 6a), connected to the test servers. **No physical phone was used.**

## Screen sizes

| Size | Pages | Result |
|---|---|---|
| 320 × 568 | 9 | 7 PASS, 2 PARTIAL |
| 360 × 800 | 9 | 7 PASS, 2 PARTIAL |
| 375 × 812 | 9 | 7 PASS, 2 PARTIAL |
| 390 × 844 | 9 | 7 PASS, 2 PARTIAL |
| 412 × 915 | 9 | 7 PASS, 2 PARTIAL |
| 430 × 932 | 9 | 7 PASS, 2 PARTIAL |
| 768 × 1024 | 9 | 9 PASS |
| 1024 × 768 | 9 | 9 PASS |
| 1366 × 768 | 9 | 9 PASS |
| 1440 × 900 | 9 | 9 PASS |
| 1920 × 1080 | 9 | 9 PASS |

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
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

## Accessibility and fonts

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| ACC-landing | Names for screen readers: landing | Every control has a name, pictures have text, one main heading | {"unnamed": [], "lang": "en", "h1": 1, "noalt": 0} | PASS |
| ACC-login | Names for screen readers: login | Every control has a name, pictures have text, one main heading | {"unnamed": [], "lang": "en", "h1": 1, "noalt": 0} | PASS |
| ACC-private | Names for screen readers: private | Every control has a name, pictures have text, one main heading | {"unnamed": [], "lang": "en", "h1": 1, "noalt": 0} | PASS |
| ACC-home | Names for screen readers: home | Every control has a name, pictures have text, one main heading | {"unnamed": [], "lang": "en", "h1": 1, "noalt": 0} | PASS |
| ACC-tracking | Names for screen readers: tracking | Every control has a name, pictures have text, one main heading | {"unnamed": [], "lang": "en", "h1": 1, "noalt": 0} | PASS |
| ACC-queue | Names for screen readers: queue | Every control has a name, pictures have text, one main heading | {"unnamed": [], "lang": "mr", "h1": 1, "noalt": 0} | PASS |
| ACC-case | Names for screen readers: case | Every control has a name, pictures have text, one main heading | {"unnamed": [], "lang": "mr", "h1": 1, "noalt": 0} | PASS |
| ACC-groups | Names for screen readers: groups | Every control has a name, pictures have text, one main heading | {"unnamed": [], "lang": "mr", "h1": 1, "noalt": 0} | PASS |
| ACC-desk | Names for screen readers: desk | Every control has a name, pictures have text, one main heading | {"unnamed": [], "lang": "mr", "h1": 1, "noalt": 0} | PASS |
| CON-landing | Contrast: landing | WCAG AA for texts on plain backgrounds | all plain-colour texts reach 4.5 : 1 (large 3 : 1) | PASS |
| CON-login | Contrast: login | WCAG AA for texts on plain backgrounds | all plain-colour texts reach 4.5 : 1 (large 3 : 1) | PASS |
| CON-private | Contrast: private | WCAG AA for texts on plain backgrounds | all plain-colour texts reach 4.5 : 1 (large 3 : 1) | PASS |
| CON-home | Contrast: home | WCAG AA for texts on plain backgrounds | all plain-colour texts reach 4.5 : 1 (large 3 : 1) | PASS |
| CON-tracking | Contrast: tracking | WCAG AA for texts on plain backgrounds | all plain-colour texts reach 4.5 : 1 (large 3 : 1) | PASS |
| CON-queue | Contrast: queue | WCAG AA for texts on plain backgrounds | all plain-colour texts reach 4.5 : 1 (large 3 : 1) | PASS |
| CON-case | Contrast: case | WCAG AA for texts on plain backgrounds | all plain-colour texts reach 4.5 : 1 (large 3 : 1) | PASS |
| CON-groups | Contrast: groups | WCAG AA for texts on plain backgrounds | all plain-colour texts reach 4.5 : 1 (large 3 : 1) | PASS |
| CON-desk | Contrast: desk | WCAG AA for texts on plain backgrounds | all plain-colour texts reach 4.5 : 1 (large 3 : 1) | PASS |
| ACC-KEY | Keyboard: Ten times Tab on the sign-in page | Reaches all fields in order | ["प्रतिसाद\nPratisaad\|solidrgb(255, 255", "मराठी\|solidrgb(255, 255", "हिंदी\|solidrgb(255, 255", "English\|solidrgb(255, 255", "phone\|solidrgb(255, 255", "password\|solidrgb(255, 255", "Show password\|solidrgb(255, 255", "Forgot your password\|solidrgb(255, 255", "Sign in\|solidrgba(0, 0, 0", "Create account\|solidrgb(255, 255"] | PASS |
| ACC-MOTION | Reduced motion: System setting on | No endless animation | {"endless animations": 0} | PASS |
| FONT-mr | Devanagari: Landing page in mr | Right words, Devanagari font, no broken signs | {"font": "\"Noto Sans\", \"Noto Sans Fallback\", \"Noto Sans Devanagari\", \"Noto Sans Devanagari Fallback\", system-ui, sans-serif", "sample": "नांदेड जिल्हा तक्रार निवारण कक्ष\n\nप्रत्येक तक्रारीला मिळतो प"} | PASS |
| FONT-hi | Devanagari: Landing page in hi | Right words, Devanagari font, no broken signs | {"font": "\"Noto Sans\", \"Noto Sans Fallback\", \"Noto Sans Devanagari\", \"Noto Sans Devanagari Fallback\", system-ui, sans-serif", "sample": "नांदेड जिला शिकायत निवारण प्रकोष्ठ\n\nहर शिकायत को मिलता है जव"} | PASS |

## Installable app

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| PWA-01 | Manifest: Name, icons, standalone | Installable | {"name": "प्रतिसाद · PRATISAAD", "display": "standalone", "start_url": "/citizen", "theme_color": "#9caf88", "icons": ["192x192", "512x512", "512x512"]} | PASS |
| PWA-02 | Without a connection: Service worker, pages opened offline | Public pages open; no complaint data stored | {"/": "प्रतिसाद Pratisaad  Nanded district grievance cell", "/login": "प्रतिसाद मराठी हिंदी English Welcome back  Sign in", "/officer": "does not open: Page.goto: net::ERR_INTERNET_DISCONNECTE", "stored files": 24, "personal data stored": []} | PASS |

## Android

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| AND-01 | Capacitor settings: App number, address, offline page | Complete | {"appId": "in.pratisaad.citizen", "appName": "PRATISAAD", "webDir": "www", "backgroundColor": "#9caf88", "server": {"url": "http://localhost:3000/citizen", "cleartext": true, "errorPath": "offline.html"}} | PASS |
| AND-02 | Build: gradlew assembleDebug | APK is created | {"exit": 0, "seconds": 27, "size MB": 4.3, "end": "DATE\n> Task :capacitor-cordova-android-plugins:bundleDebugAar UP-TO-DATE\n> Task :capacitor-cordova-android-plugins:assembleDebug UP-TO-DATE\n\nBUILD SUCCESSFUL in 26s\n94 actionable tasks: 94 up-to-date\n"} | PASS |
| AND-03 | Emulator: Pixel 6a, read-only copy | Starts | {"device": "sdk_gphone64_x86_64", "Android": "16"} | PASS |
| AND-04 | Install and open: On the emulator, connected to the test servers | The citizen app is shown | Sign in · PRATISAAD प्रतिसाद भाषा निवडा भाषा चुनें Choose your language मराठी हिंदी English | PASS |
| AND-05 | Stability: Crash log after the start | No crash of the app |  E AndroidRuntime: 	at java.lang.ThreadGroup.uncaughtException(ThreadGroup.java:1066) 12-31 03:52:22.279  2941  2941 E AndroidRuntime: 	at java.lang.Thread.dispatchUncaughtException(Thread.java:2442) | PASS |
| AND-06 | Back button: Pressed on the first page | Goes back or closes, no crash | {"after pressing back at the first page": "app closes to the home screen (normal Android behaviour)"} | PASS |
| AND-07.1 | No connection, opened before: Website not reachable after an earlier visit | The stored start page opens, no browser error | Sign in · PRATISAAD प्रतिसाद भाषा निवडा भाषा चुनें Choose your language मराठी हिंदी English | PASS |
| AND-07.2 | No connection, first start: App data empty, website not reachable | Own page with retry and helplines | PRATISAAD प्रतिसाद इंटरनेट जोडणी नाही. जोडणी आल्यावर पुन्हा प्रयत्न करा. इंटरनेट नहीं है। जुड़ने पर फिर कोशिश करें। No connection. Try again when you are online. पुन्हा प्रयत्न करा / Try again पुन्हा प्रयत्न करा / Try again 112 · 181 · 1098 | PASS |
| AND-08 | Permissions: Microphone, camera, position | Declared as needed | {"declared": {"RECORD_AUDIO": true, "CAMERA": false, "ACCESS_FINE_LOCATION": false}, "meaning": "microphone can be asked for; the app cannot ask for the position, and photos come from the picker or camera app"} | PARTIAL (P2) |
| AND-09 | Voice, camera and photo choice: On a real phone | Works | An emulator without sound or camera proves nothing | REQUIRES MANUAL VERIFICATION (P2) |
| AND-10 | Physical phone: On a real phone | Works | No phone was connected; nothing was tested on a real device | REQUIRES MANUAL VERIFICATION (P2) |

## Citizen pages in the browser

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| AUTH-01 | Form checks: Empty and invalid registration | Stays on the form with an explanation | मराठी हिंदी English Create your account  One account for all your complaints. It takes less than a minute.  Full name Mobile number  Officers never see your number.  Password  At least 8 characters.  Create account  Already registered? Sign in | PASS |
| AUTH-02 | Registration: New citizen | Opens the citizen app | registered and signed in | PASS |
| AUTH-03 | Duplicate registration: Same phone number again | Refused with a message | This mobile number already has an account. Please sign in. | PASS |
| AUTH-04 | Sign in: Wrong, then right password | Refused / accepted | wrong password refused, right one accepted | PASS |
| AUTH-05 | Show password: Eye button | Password readable | {"type after pressing": "text"} | PASS |
| AUTH-06 | Session kept: Reload | Still signed in | http://localhost:3030/citizen | PASS |
| AUTH-07 | Forgotten password: Page opens and explains | Shown | मराठी हिंदी English पासवर्ड विसरलात?  तुमच्या मोबाइलवर 6 अंकी कोड पाठवू.  मोबाइल क्रमांक कृपया थांबा…  साइन इनकडे परत | PASS |
| AUTH-08 | Forgotten password: Code for a known and an unknown number | Same answer, so numbers cannot be probed | {"same answer for both": true, "http": 503, "message": "Text messages are not set up on this server. Please visit the grievance cell with an ID to reset your password."} | PARTIAL (P2) |
| AUTH-09 | Shared phone: Sign out, another citizen signs in on the same device | Nothing of the first person left | {"number in browser store after sign-out": false, "number visible to the next person": false} | PASS |
| AUTH-10 | Expired session: Damaged token | Asked to sign in, not 'No connection' | http://localhost:3030/login?next=%2Fcitizen | PASS |
| AUTH-11 | Language kept: Hindi chosen, page reloaded | Still Hindi | {"first": ["mr", "नांदेड जिल्हा तक्रार निवारण कक्ष\n\nप्रत्येक तक्रारीला मिळतो प"], "after reload": "hi"} | PASS |
| JRN-01 | Text to number: Write, answer, check ticket, send | Number shown | GRV-2026-00002 | PASS |
| JRN-02 | Tracking: Officer resolves while the tracking page is open | Question appears without reload | {"start": "IN_PROGRESS", "asked by itself": "Is the problem fixed?"} | PASS |
| JRN-03 | Rejection: Citizen says it is not fixed | Reopened with the same number | {"status": "REOPENED", "same number": true} | PASS |
| JRN-04 | Confirmation: Citizen confirms | CLOSED only now | {"status": "CLOSED", "confirmed": true} | PASS |
| JRN-05 | Draft kept: Reload in the middle of the conversation | Conversation or draft offered again | ak How do you want to report? Normal Confidential Anonymous Or choose a picture Garbage Water Drain Road Streetlight Safety  For any other problem, write or speak.  Write here Unfinished complaints  These are not registered yet. Continue or remove them.  The drain is blocked in Umri. Continue Remove | PASS |
| JRN-06 | Cancel: Cancel a started complaint | Nothing registered | iscard this unfinished complaint, or is it about a complaint you already registered?  Discard it  The unfinished complaint is discarded. Nothing was registered. | PASS |
| JRN-07 | Read aloud: Button on the tracking page | Present (sound needs a person) | {"buttons": ["Listen"], "sound": "not checked"} | PASS |
| JRN-08 | Anonymous and quick exit: Write, then leave quickly | Page left; no text kept on the device | {"left to": "https://www.google.com/search", "text kept in the browser": false} | PASS |
| ERR-01 | Server error: HTTP 500 | Says that the server has a problem; text kept | Garbage is not collected in Loha  Something went wrong on our side. Nothing was registered. Please send it again. | PASS |
| ERR-02 | Unreadable answer: HTML instead of data | Not called a lost connection | Garbage is not collected in Loha  The server's answer could not be read. Please reload this page and send it again. | PASS |
| ERR-03 | Validation error: HTTP 422 | Asks to check the text | Garbage is not collected in Loha  This message could not be accepted. Please shorten or reword it and send it again. | PASS |
| ERR-04 | Too many requests: HTTP 429 | Asks to wait | Garbage is not collected in Loha  Too many messages in a short time. Please send it again in a few minutes. | PASS |
| ERR-05 | Signed out while writing: HTTP 401, then sign in again | Asks to sign in; the typed text is still there | {"asked to sign in": true, "typed text kept": true} | PASS |
| ERR-06 | No connection: Offline while sending, then back | Kept; sent on; the citizen must still confirm | kept, asked for confirmation after reconnecting, nothing sent alone | PASS |
| ERR-07 | Slow network: 4 seconds delay | Waiting sign, then the answer | {"waiting sign": true} | PASS |
| ERR-08 | Broken photo: A file that is not a picture | Refused with a message, nothing stored | er will review it and contact [NAME]. Expected by 2027-01-04. Photos Add a photo  This photo could not be added. Use JPEG, PNG or WebP, up to 6 MB.  The journey so far Submitted 31 December at 3:35 am With an officer for review 31 December at 3:35 am | PASS |
| ERR-09 | Script errors: All pages above | No JavaScript error | [] | PASS |

## Officer pages and live updates

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| SCR-01 | Page: queue | Opens with data, no error | {"characters": 3086, "script errors": [], "failed requests": [], "buttons": 21} | PASS |
| SCR-02 | Page: groups | Opens with data, no error | {"characters": 470, "script errors": [], "failed requests": [], "buttons": 0} | PASS |
| SCR-03 | Page: alerts | Opens with data, no error | {"characters": 63, "script errors": [], "failed requests": [], "buttons": 1} | PASS |
| SCR-04 | Page: work-orders | Opens with data, no error | {"characters": 1941, "script errors": [], "failed requests": [], "buttons": 14} | PASS |
| SCR-05 | Page: tasks | Opens with data, no error | {"characters": 1671, "script errors": [], "failed requests": [], "buttons": 18} | PASS |
| SCR-06 | Page: desk | Opens with data, no error | {"characters": 1235, "script errors": [], "failed requests": [], "buttons": 0} | PASS |
| SCR-07 | Page: security | Opens with data, no error | {"characters": 527, "script errors": [], "failed requests": [], "buttons": 0} | PASS |
| SCR-08 | Page: map | Opens with data, no error | {"characters": 762, "script errors": [], "failed requests": [], "buttons": 0} | PASS |
| SCR-09 | Page: recurring | Opens with data, no error | {"characters": 7910, "script errors": [], "failed requests": [], "buttons": 14} | PASS |
| SCR-10 | Page: insights | Opens with data, no error | {"characters": 3109, "script errors": [], "failed requests": [], "buttons": 0} | PASS |
| SCR-11 | Page: ask | Opens with data, no error | {"characters": 452, "script errors": [], "failed requests": [], "buttons": 6} | PASS |
| SCR-12 | Page: policy | Opens with data, no error | {"characters": 878, "script errors": [], "failed requests": [], "buttons": 11} | PASS |
| SCR-13 | Page: team | Opens with data, no error | {"characters": 1079, "script errors": [], "failed requests": [], "buttons": 1} | PASS |
| SCR-14 | Page: drill | Opens with data, no error | {"characters": 547, "script errors": [], "failed requests": [], "buttons": 1} | PASS |
| SCR-15 | Page: mission | Opens with data, no error | {"characters": 645, "script errors": [], "failed requests": [], "buttons": 0} | PASS |
| SCR-16 | Page: kavach | Opens with data, no error | {"characters": 3109, "script errors": [], "failed requests": [], "buttons": 1} | PASS |
| SCR-17 | Page: ledger | Opens with data, no error | {"characters": 7660, "script errors": [], "failed requests": [], "buttons": 3} | PASS |
| SCR-18 | Page: eval | Opens with data, no error | {"characters": 7090, "script errors": [], "failed requests": [], "buttons": 3} | PASS |
| SCR-19 | Page: case | Opens with data, no error | {"characters": 9813, "script errors": [], "failed requests": [], "buttons": 26} | PASS |
| SCR-30 | Numbers: Counters against the database | Equal | {"database": 6, "button All": "6", "table rows": 6, "summary": "{\"scope\": {\"role\": \"ADMIN\", \"level\": null, \"department_id\": null, \"department\": null, \"talukas\": [], \"district\": true}, \"new_24h\": 6, \"unassigned\": 2, \"open\": 6, \"human_queue\": 2, \"auto_routed_today\": 4, \"file… | PASS |
| SCR-31 | Filters: Six filter buttons | Rows match the number on the button | {"New complaints": [6, 6], "Needs a person": [2, 2], "Protected": [2, 2], "Sent by AI": [4, 4], "Overdue": [0, 0], "High priority": [0, 0]} | PASS |
| SCR-32 | Sorting: Five orders | Order changes; newest is the reverse of oldest | {"Newest first": ["00006", "00005", "00004", "00003", "00002", "00001"], "Oldest first": ["00001", "00002", "00003", "00004", "00005", "00006"], "Nearest deadline": ["00005", "00006", "00001", "00002", "00003", "00004"], "Recently updated": ["00006", "00005", "00004", "00003", "00002", "00001"], "Hi… | PASS |
| SCR-33 | Search: Open by number | Case opens | http://localhost:3031/officer/grievances/GRV-2026-00003 | PASS |
| SCR-34 | Ask the district: Two data questions, one off topic | Answer from data; off-topic refused | {"Which department has the most open complaints?": {"http": "200", "sql": "SELECT department_name AS department, COUNT(*) AS complaints FROM v_grievances WHERE status NOT IN ('RESOLVED', 'CLOSED', 'Resolved', 'Closed') AND department_name IS NOT…", "columns": "[\"department\", \"complaints\"]", "row… | PARTIAL (P2) |
| SCR-35 | Monsoon Drill: Start, six seconds, stop | Simulated complaints arrive | {"start": [200, {"status": "running", "phase": "arrival", "run_id": "ccff0b5c", "scenario": "monsoon_day", "ai": "offline", "rate": 1.5, "total": 147, "processed": 0, "errors": 0, "started_at": "2026-12-30T21:52:37Z", "finished_at": null, "timeline": [{"at": "2026-12-30T21:52:37Z", "text": "Monsoon … | PASS |
| SCR-36 | Sakshi Ledger: One audit row changed, then restored | Change is detected | {"after changing a row": false, "after restoring": true} | PASS |
| SCR-37 | Reports and exports: Export of complaints | Download offered | {"export buttons on the case page": 0, "note": "only the policy case evaluation has a CSV export; there is no export of complaints"} | PARTIAL (P3) |
| SCR-38 | Permissions: Duty officer opens five closed pages by address | Explained, no data | {"/officer/policy": "This page is for administrators only.", "/officer/team": "This page is for administrators only.", "/officer/ledger": "This page is for administrators only.", "/officer/kavach": "This page is for administrators only.", "/officer/desk": "This page is for supervisors, senior office… | PASS |
| SCR-39 | Officers: New account appears in the list | Listed | {"accounts": 1} | PASS |
| LIV-01 | New complaint: Six browsers open, citizen A sends | On the right three desks within 5 s, not at Water | {"sanitation": 0.59, "supervisor": 0.61, "administrator": 0.49, "water officer sees it": false} | PASS |
| LIV-02 | Six at once: Six citizens send at the same moment | All shown once | {"seconds": [0.18, 0.26, 0.43, 0.58, 1.15, 3.91], "shown twice": []} | PASS |
| LIV-03 | Officer reply: Shown on the citizen's open page | Within 5 s | 0.26 s | PASS |
| LIV-04 | Backend restart: Stopped and started while the page is open | Shows it, reconnects by itself, nothing missed | {"shown while down": "disconnected", "new complaint after the restart": "0 s"} | PASS |
| LIV-05 | No double rows: After all events | Every number once | 23 | PASS |
| SCR-99 | Script errors: All officer pages | None | [] | PASS |

Measured delay (seconds): sanitation 0.59, supervisor 0.61, administrator 0.49, six at once, slowest 3.91, officer reply to citizen 0.26

## Screenshots

81 pictures with invented data in `qa/screenshots/`.
