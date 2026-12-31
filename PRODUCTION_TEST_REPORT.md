# Production test report

**Nothing has been deployed yet, so nothing on this page is a live test.** Results from 31 December 2026, `production` branch, code of commit `f365662`. AI answers came from the offline rules; live Gemini was not used.

## Tests before the deployment

| Check | Where | Result |
|---|---|---|
| Backend tests | Windows PC | 1,162 passed, 0 failed (31 are new) |
| Backend tests and offline safety check | Linux, GitHub Actions | Passed |
| Browser tests | Windows PC | 134 of 135 passed in the full run. The one failure expected a person to accept their own photo, which is now forbidden. After the test was changed, its whole file (24) and the other files using the same helper (36) passed |
| Lint, types, production build of the website | Windows PC and Linux | Passed |
| Server image | Linux, GitHub Actions | Builds, runs as an ordinary user, and takes over a disk that belongs to root |
| Start without secrets | Linux | Refused; the missing settings are named, never their values |
| Container replaced on the same disk | Linux | Same complaints and photo, audit chain intact, policy still V4 |
| Audit edit, clock jump | Linux | Both answer 403 |

The automated tests cover all seven extensions. They have not been checked on a live server.

## Changed copies of photos

Generated pictures, 2,000 pairs. No real photos were used.

| | Before | Now |
|---|---|---|
| Mirrored copies found | 0 of 80 | 80 of 80 |
| Honest pictures wrongly reported | 0 of 960 | 0 of 960 |
| Copies turned by 3 degrees found | 22 of 80 | 22 of 80, still a weakness |

## Memory and speed

Measured with the memory and processor limits of the Render plans. Citizens send complaints without pause, every fourth one with a 12-megapixel photo, so this is heavier than ordinary use.

| Server | Load | Highest memory | Result |
|---|---|---|---|
| 512 MB, 0.5 CPU | 2 citizens and 2 officers at once, 100 complaints | 469 MB | Passed, almost no reserve |
| 512 MB, 0.5 CPU | 10 citizens and 4 officers at once, 300 complaints | 512 MB, limit reached 143 times | Passed once; in an earlier run the server stopped answering |
| 2 GB, 1 CPU | 10 citizens and 4 officers at once, 1,000 complaints | 758 MB | Passed, 0 errors |

The cause of the stop in the earlier run was not recorded; running out of memory is the likely reason. Memory use grows with the number of complaints and was about 200 MB again after a restart. On 512 MB, checking a photo of finished work took 10 to 16 seconds, and the slowest opening of the complaint list 38 seconds.

**Conclusion:** 512 MB is enough for a short demonstration with a few people. Real use needs 2 GB.

## To check on the live system

Not done yet. Use invented names only.

1. The website and `/api/health` open; `disk_attached` is `true`.
2. A citizen registers, signs in, and files a complaint in Marathi, Hindi and English.
3. The assistant asks for missing information and rejects meaningless text.
4. A complaint outside Nanded district is refused.
5. A photo can be added; the position is used only after consent.
6. An anonymous complaint can be opened with its private code, and not with its number alone.
7. A confidential complaint shows no name and no building name to officers.
8. A duty officer sees only their department.
9. A supervisor and a senior officer sign in and see the right cases.
10. Officer pages and administrator requests are refused without the right account.
11. Extension 1: policies V2, V3 and V4 activate; a faulty file is refused.
12. Extension 2: an instruction hidden in a complaint is ignored and logged.
13. Extension 3: linked tasks wait for each other; a hand-off loop is stopped.
14. Extension 4: a reused or mirrored photo is reported; the uploader cannot accept it, a second person can.
15. Extension 5: a complaint written without a connection arrives exactly once.
16. Extension 6: a recurring problem is shown with its earlier cases.
17. Extension 7: a dispute reopens the same number. A missed deadline must be awaited, because the clock cannot be moved.
18. Two complaints about one problem are grouped and keep their own numbers.
19. A new complaint appears on the officer's screen without reloading.
20. After **Restart service**, the complaint, photo, accounts and policy are still there.

## Known limits

- Email, SMS, WhatsApp and department webhooks are simulated until accounts are entered. Without SMS, citizens cannot reset a forgotten password themselves.
- Building names are recognised by words such as apartment, society, heights or निवास. A building without such a word can still be visible.
- The Kavach page files test complaints into the real database. Do not run it on a system with real complaints.
- One server only: every deployment or restart interrupts the service briefly.
- The deadline forecast is weak (AUC 0.625). It is a hint, not a decision.
