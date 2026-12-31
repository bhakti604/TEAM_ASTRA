# Optional location with photos

31 December 2026. Built and tested on this computer. Not deployed.

## In short

A citizen can add a photo and, if they want, their location to a complaint. Location is never required and never requested by itself. A position counts only after the citizen has answered "Is this where the problem is happening?" with yes.

## What the citizen does

| Step | What happens |
|---|---|
| The ticket, or the question "where is it?" | A card "Photo and place (optional)" offers **Take Photo**, **Upload from Gallery**, **Use my current location (Optional)**, **Enter location manually** and **Continue without GPS** |
| Press "Use my current location" | The phone is asked once. The page never follows the citizen |
| A position arrives | A small map, the taluka and the accuracy are shown, with **Yes, use this location**, **Change location**, **Enter manually** and **Remove GPS location** |
| The photo was taken elsewhere | "Your current location is different from the photograph location. Where is the actual problem?" The citizen chooses |
| The position is in another taluka than the text | The citizen is asked which is right. Written text is never replaced silently |
| The taluka is changed afterwards | The position is dropped and not sent |
| After sending | **Remove my shared location** deletes the position. The written place stays |

All texts are in Marathi, Hindi and English, in the wording you gave.

## When there is no position

Refused, GPS off, no signal, timeout, unsupported browser, no name found, no connection: each has its own message, the browser is not asked again by itself, and the complaint can be sent. The priority is the same with and without a location. With poor accuracy (over 1 km) the citizen chooses the taluka.

## Location inside a photo (EXIF)

1. The app reads the photo **on the phone** and tells the citizen if it contains a place.
2. **No:** the app makes a clean copy without the place, time or phone model and sends only that. If cleaning fails, the photo is not sent.
3. **Yes:** the photo is sent with its place. The server keeps the position as a separate value, and the picture shown to others has no hidden details.
4. **Anonymous complaints:** the place is always removed, without a question.
5. The server repeats the rule: without consent it does not store a photo position, whatever a client sends.

## Nanded only

- The rule applies to the confirmed place of the problem, not to where the citizen is.
- A citizen in Amravati can report a problem in Mahur. A citizen in Nanded cannot report one in Amravati.
- A confirmed position that is clearly outside is refused by the server too. Near the border the answer is "not sure", and the citizen chooses the taluka.

**This is an approximation.** The project has no official boundary map, so the answer comes from the 16 taluka centres and 19 towns around the district. The nearest centre is not always the right taluka. That is why the citizen always confirms.

## Privacy

| Complaint | What is kept |
|---|---|
| Normal | The position, in its own table, with a photo position only after consent |
| Confidential | Rounded to about 1 km. Officers do not see it. If the citizen agreed to use a photo's place, it also stays inside the encrypted original |
| Anonymous | No position. Only that one helped to find the taluka |
| Protected later | The position is rounded and photo positions are deleted |

- Positions are not in lists, maps, exports, live updates, the audit log or AI requests. Only the department that leads the case and the district coordination see them, on the page of that case.
- No map service is used. The small map is drawn on the phone.
- Photos that wait for a connection stay on the phone until they are sent. For private complaints they stay only in memory.

## Grouping

Two confirmed places are one more signal, together with meaning, cause and time:

- up to 50 m apart, both accurate: counts as the same place
- up to 150 m: supports a group, but does not make it certain, because two bins can stand 100 m apart
- more than 500 m: speaks against a group

A position alone never groups complaints, and complaints without one are compared as before.

## Officers

The case page has a **Location check**: status, written place, the citizen's confirmed place, the photo's place, the officer's own position, distances, accuracy and time. **Record that I am at the site** measures once.

Status words: Citizen-confirmed location, GPS-assisted location, Manual location, Location unavailable, Requires location review. A missing or different position is never called suspicious.

## Tests

Run on 31 December 2026, all on test databases.

| Check | Result |
|---|---|
| Complete backend suite | 1,088 passed, 0 failed, 0 skipped |
| Complete browser suite (all features) | 122 passed, 0 failed, 0 skipped |
| Browser tests of location and photos (part of the 122), position simulated by the browser | 24 passed |
| Android app on an emulator, position set in the emulator | 10 of 10 checks passed |
| TypeScript, ESLint, production build, Android debug build | no errors |
| Real phone with a real GPS receiver | **not tested** |

The emulator run covered: installing, no location question before the button, Android's own question after it, refusing (the complaint can still be sent), allowing, recognising Mahur, registering the complaint, and no crash. It needed several attempts because the emulator was slow and showed its own "System UI isn't responding" box; the test script was changed for that, not the app.

During the work, four identical reports sent at the same moment sometimes ended in two groups instead of one. The grouping now looks again for an existing group before it opens a new one. The test then passed 16 of 16 repeats.

## Not tested, and limits

- **No real phone and no real GPS receiver was used.** All positions were simulated by the browser or the emulator. Real accuracy, time to a first fix, and behaviour indoors are unknown.
- The camera button was checked for the right setting. No photo was taken with a real camera.
- Phones share a location only with `https` pages and `localhost`. On an address like `http://192.168.1.5:3000` the app says so and continues without GPS.
- Village names are not found from a position. The citizen can write the village.
- HEIC photos are not accepted by the server. iPhones usually convert them to JPEG when uploading in a browser; this was not tested.
- An official taluka boundary file would make the taluka reliable near borders.

## Files

| Part | Files |
|---|---|
| Server | `backend/app/services/place.py` (new), `api/intake.py`, `api/photos.py`, `services/similarity.py`, `services/evidence.py`, `services/privacy.py`, `db/models.py` |
| Citizen | `frontend/components/citizen/PlaceAndPhoto.tsx`, `PhotoPicker.tsx`, `frontend/lib/exif.ts`, `lib/held.ts` (new); `PhotoBox.tsx`, `cards.tsx`, `ChatApp.tsx`, `lib/i18n.ts` |
| Officer | `frontend/components/officer/CaseLocation.tsx` (new), `CaseDetail.tsx` |
| Android | `AndroidManifest.xml`: location permission, GPS hardware not required |
| Database | New table `case_locations`; new empty columns in `grievances`, `photos`, `officers`. Existing rows were not changed |
| Tests | `backend/tests/test_place.py`, `e2e/test_place.py`, `qa/t_android_gps.py` |
