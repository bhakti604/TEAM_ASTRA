# Complaints only from Nanded district

**Date:** 31 December 2026. Local work only; nothing is deployed.

## Result

PRATISAAD registers complaints only for the 16 talukas of Nanded district. It recognises other districts, cities and states, says so clearly, and lets the citizen correct the place. No number, department, group, deadline, work order or message is created for an outside place.

## Before, and why

| Before | Cause |
|---|---|
| "Garbage in Amravati" was treated as an unknown village, then asked for a taluka of Nanded | Only places inside the district were known |
| Choosing any taluka was enough to register it | The server checked the taluka, not the place in the words |
| "I live in Pune, but the road in Mahur is broken" could be misread | Home and place of the problem were not told apart |

## How it works now

- `backend/app/services/area.py` knows the districts and larger cities of Maharashtra, and Indian states and large cities elsewhere, in English, Marathi and Hindi.
- It separates three things: where the person lives, a direction ("the road to Pune") and where the problem is. Only the last one counts.
- The rule is enforced where a complaint is written to the database, so no path can go around it. The conversation asks earlier, to be friendly.

| Path | Checked |
|---|---|
| Normal, confidential and anonymous complaints | Yes |
| Voice (after it becomes text) | Yes, same path |
| Direct API call, also by an officer | Yes |
| Edited ticket, resumed draft | Yes |
| Message waiting on the phone without a connection | Yes. Answered once, then removed from the waiting list |
| Each part of a message with several problems | Yes, on its own |
| Imported complaints | Yes, if they use the normal function that creates complaints. There is no bulk import of live complaints |

The answer to a refused request (HTTP 422):

```json
{"code": "OUTSIDE_JURISDICTION", "supported_district": "Nanded", "registration_allowed": false, "can_correct_location": true}
```

## Sample conversation

> **Citizen:** Garbage is not collected in Amravati city.
>
> **PRATISAAD:** PRATISAAD currently accepts complaints only within Nanded district. Amravati is outside our service area. If you entered the wrong location, you can correct it.
>
> *Correct location · Start another complaint · Cancel · Find the right service*

"Find the right service" shows two official sites: Aaple Sarkar (grievances.maharashtra.gov.in) and CPGRAMS (pgportal.gov.in). Both addresses answered when checked. Nothing is sent to them.

| Message | Decision |
|---|---|
| I live in Amravati, but the road near Mahur bus stand is damaged | Accepted, Mahur |
| I am from Nanded but the garbage problem is in Amravati | Outside |
| Garbage is not collected in Ram Nagar | "Is this Ram Nagar in Nanded district? Please mention the city, taluka or a nearby landmark." |
| An unknown village | Not refused and not assumed: the taluka is asked |
| Garbage in Itwara, Nanded and a broken streetlight in Pune | Itwara goes on, Pune waits for a correction |
| A live wire fell in Pune, people are hurt | The emergency advice (112) is shown first, whatever the place |

## Existing data

Nothing was deleted or changed. Old complaints from outside the district stay as they are.

## Tests

- `backend/tests/test_jurisdiction.py`: all 16 talukas, 11 outside messages, home and direction wording, three languages, edited, resumed, direct, anonymous and repeated requests
- `e2e/test_improvements.py`: correction in the browser, official links, a message sent without a connection, Marathi text
- Whole project: 1,047 backend tests and 98 browser tests passed (final code, browser suite in one run)

| Offline measurement | Inside accepted | Outside refused | Unclear place asked |
|---|---|---|---|
| First set, first run | 13 of 15 | 15 of 15 | 4 of 4 |
| First set, after corrections | 15 of 15 | 15 of 15 | 4 of 4 |
| **New messages, never used for tuning** | **4 of 5** | **6 of 6** | **2 of 2** |

The miss was "We shifted from Mumbai; in Umri the tap water is dirty": the assistant asked which place is meant, and registered nothing wrong. **Live Gemini: not measured** (no key).

## Limits

- The lists hold districts and larger towns, not every village in India. An outside village without its district is asked about. If the citizen then says it is in a Nanded taluka, that is believed.
- Official village codes (LGD) are not part of the project data, so none are used or invented.
- "Malegaon" and "Shirur" exist in several districts and are asked about.
