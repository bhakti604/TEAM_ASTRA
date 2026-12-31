# Hackathon readiness

**The project can be demonstrated with confidence, on the local computer and with the offline rules. It is not ready for real citizens:** one privacy problem (B01) and one gap in the photo evidence (B10) are open, nothing has been measured with Gemini, and no message channel is connected.

- **Test execution coverage:** 587 / 600 = 97.8% (cases really carried out / cases listed)
- **Pass rate among executed tests:** 539 / 587 = 91.8%
- **Verified requirement completion:** 48 / 68 = 70.6% (every case of the requirement passed); a further 16 are partly verified
- **Requirements not verified:** 4 / 68 = 5.9%
- **Automated tests of the project (counted separately):** 1145 passed, 0 failed, 0 skipped, of 1145

## The 18 areas

| Area | Cases | State | Remark |
|---|---|---|---|
| Citizen application | 27 PASS, 1 PARTIAL | Works, with open points | Password reset needs SMS |
| Officer dashboard | 16 PASS, 1 PARTIAL | Works, with open points | 'Ask the district' is weak without Gemini |
| Administrator dashboard | 11 PASS, 1 PARTIAL | Works, with open points | No export of complaints |
| AI intelligence | 112 PASS, 2 FAIL, 6 PARTIAL | Works, with open points | Offline rules only; Gemini not tested |
| Complaint grouping | 10 PASS, 1 PARTIAL | Works, with open points | No wrong group; photo content not understood |
| Multi-issue processing | 9 PASS, 1 FAIL | Works, with open points | One wording is not split, but asked |
| Nanded jurisdiction | 32 PASS, 10 PARTIAL | Works, with open points | No outside complaint registered; some spellings asked again |
| Anonymous reporting | 9 PASS | Verified |  |
| Confidential reporting | 32 PASS, 3 FAIL | Works, one privacy problem open | Building names stay readable (B01) |
| Multi-department coordination | 94 PASS, 1 NOT IMPLEMENTED | Works, with open points | D009 has no category |
| Live synchronisation | 5 PASS | Verified | Measured below 1 s for one complaint |
| Seven official extensions | 52 PASS, 2 FAIL | Works, with open points | Extension 4: mirrored photo can be accepted by its own supervisor (B10) |
| Mobile application | 52 PASS, 13 PARTIAL, 2 REQUIRES MANUAL VERIFICATION | Works, with open points | Emulator only, no physical phone |
| Privacy and access control | 45 PASS, 3 FAIL | Works, one privacy problem open | B01 is open |
| External integrations | 1 PASS, 7 BLOCKED, 3 REQUIRES MANUAL VERIFICATION | Built, but not connected | No keys; nothing leaves the system |
| Performance | 12 PASS, 1 FAIL | Works, with open points | Good up to 1,000 open complaints |
| Hackathon demonstration readiness | 73 PASS, 2 FAIL | Works, with open points | Ready with the offline rules |
| Production deployment readiness | 15 PASS, 1 FAIL, 1 PARTIAL, 7 BLOCKED, 5 REQUIRES MANUAL VERIFICATION | Not ready | B01, B10, keys, persistent database, tests with Gemini and on phones |

## Twelve answers

**1. What is fully working?** Registration and sign-in, the way from complaint to closure, the ticket, tracking, drafts and offline sending, anonymous reports, all 60 department accounts and their separation, linked tasks, live updates, six of the seven extensions without any open point, the audit chain and data integrity.

**2. What is partially working?** Unusual spellings and corrections in the chatbot, one form of combined complaint, grouping of differently worded reports, 'Ask the district', speed with 5,000 open complaints, links and labels on very small phones.

**3. What is broken?** Hiding of building names in addresses (B01). A supervisor can use a mirrored photo as proof and accept it alone (B10). Deadlines in some messages are in UTC (B16). Among equal priorities the newest case comes first (B02). No main path is broken.

**4. What is missing?** Priority ageing, an emergency alarm for officers, categories for D009 and for power cuts, an export of complaints, camera and position permission in the Android app.

**5. What requires credentials?** Gemini (language, embeddings, picture content, server transcription), Langfuse, SMTP, Twilio, department webhooks.

**6. What requires manual testing?** Voice input and read-aloud, the wording in Marathi and Hindi, a screen reader, the real administrator sign-in. See the checklist.

**7. What requires physical device testing?** Camera, microphone, position and installation on a real Android phone.

**8. What should be fixed first?** B01 (address) and B10 (own photo accepted), then B16 (UTC), B02 (order of equal cases) and B03 (emergency alarm).

**9. Are all seven extensions individually verified?** Yes, each requirement was run separately. Six passed completely. Extension 4 has one open problem: mirrored copies and self-approval by a supervisor (B10).

**10. Are the judges' concerns fully addressed?** Departments: yes; accounts, separation, hand-offs and coordination passed. Privacy: almost; anonymous reporting passed completely, confidential reporting has the open point B01.

**11. Can the project be demonstrated confidently?** Yes. Say openly that the AI runs on offline rules and that messages are simulated. Avoid addresses with a building name and questions outside the prepared ones in 'Ask the district'.

**12. Is the project ready for deployment?** No. First B01 and B10, keys for the chosen services, a persistent database (SQLite on a free host loses data after a restart), a test with Gemini, a test on real phones and a check by a second person of the privacy rules.

## Fix first

| ID | Severity | Problem | Root cause | Suggested fix | Cases |
|---|---|---|---|---|---|
| B01 | P0 | Part of a home address stays readable for officers, also in confidential complaints: 'Flat 12, Sai Krupa Apartment' becomes '[ADDRESS], Sai Krupa Apartment' | services/pii.py: the pattern for flat and house numbers (_HOUSE) ends at the comma, so the building name behind it is not taken. Name, phone, mail, Aadhaar, PAN and bank details are hidden correctly. | Take the building or society name (Apartment, Society, Nagar, Heights, अपार्टमेंट, सोसायटी …) after the number as well; add the three cases as automated tests | PRV-30.13, PRV-41, PRV-42 |
| B10 | P1 | A supervisor can prove a repair with a mirrored copy of the 'before' photo and accept it alone | The comparison (services/evidence.py) was built for the same picture, cuts, sizes and brightness. A mirrored copy counts as plausible, and api/photos.py asks for a second person only when a photo was flagged. In the test one supervisor uploaded the copy, accepted it and resolved the case. A duty officer cannot do this, and the citizen must still confirm. Copies turned by 3 degrees are mostly missed as well. | Compare a mirrored version as well; never let the person who uploaded a photo accept it | EVA-31, EXT4-01.8, EXT4-06 |
