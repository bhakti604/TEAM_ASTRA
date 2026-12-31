# Department login verification

Checked on 31 December 2026 on the running local application (`localhost:3000` and `localhost:8000`, database `backend/pratisaad.db`). No passwords are in this file.

## Result

- **60 of 60 officer accounts and the administrator signed in through the real login page** and saw the desk of their own department and level.
- All 20 departments have a duty officer, a supervisor and a senior officer.
- No officer account saw a complaint led by another department. Only the administrator and the coordination cell (D020) see the whole district.

## Why only Sanitation worked before

| Finding | What was done |
|---|---|
| `water001` was **switched off**. The audit log shows the administrator account switching it on and off three times within four seconds, ending with off | Switched on again, with an audit entry. "Deactivate" now needs a second press |
| A switched-off account got the answer "Wrong username or password", which looks like a wrong password | With the right password it now says that the account is switched off. A wrong password still gets the general answer |
| The password of `officer001` was missing in the private file, because it was set separately | Added to the file. The password itself was not changed |
| The other 58 accounts existed and their saved passwords were right | Nothing was changed. No password was reset and no account was created twice |

## Every account

"Login" and "Dashboard": real browser, live application, read only. "Routing": automatic test with a temporary database, see below.

| Department | ID | Username | Level | Account | Login | Dashboard | Routing |
|---|---|---|---|---|---|---|---|
| Public Works Department | D001 | `pwd001` | Duty | active | passed | passed | passed |
| Public Works Department | D001 | `pwd.supervisor` | Supervisor | active | passed | passed | passed |
| Public Works Department | D001 | `pwd.senior` | Senior | active | passed | passed | passed |
| Water Supply Department | D002 | `water001` | Duty | active | passed | passed | passed |
| Water Supply Department | D002 | `water.supervisor` | Supervisor | active | passed | passed | passed |
| Water Supply Department | D002 | `water.senior` | Senior | active | passed | passed | passed |
| Sanitation Department | D003 | `officer001` | Duty | active | passed | passed | passed |
| Sanitation Department | D003 | `sanitation.supervisor` | Supervisor | active | passed | passed | passed |
| Sanitation Department | D003 | `sanitation.senior` | Senior | active | passed | passed | passed |
| Public Health Department | D004 | `health001` | Duty | active | passed | passed | passed |
| Public Health Department | D004 | `health.supervisor` | Supervisor | active | passed | passed | passed |
| Public Health Department | D004 | `health.senior` | Senior | active | passed | passed | passed |
| Electricity Distribution Department | D005 | `electricity001` | Duty | active | passed | passed | passed |
| Electricity Distribution Department | D005 | `electricity.supervisor` | Supervisor | active | passed | passed | passed |
| Electricity Distribution Department | D005 | `electricity.senior` | Senior | active | passed | passed | passed |
| Revenue Department | D006 | `revenue001` | Duty | active | passed | passed | passed |
| Revenue Department | D006 | `revenue.supervisor` | Supervisor | active | passed | passed | passed |
| Revenue Department | D006 | `revenue.senior` | Senior | active | passed | passed | passed |
| Rural Development Department | D007 | `rural001` | Duty | active | passed | passed | passed |
| Rural Development Department | D007 | `rural.supervisor` | Supervisor | active | passed | passed | passed |
| Rural Development Department | D007 | `rural.senior` | Senior | active | passed | passed | passed |
| Municipal Administration | D008 | `municipal001` | Duty | active | passed | passed | passed |
| Municipal Administration | D008 | `municipal.supervisor` | Supervisor | active | passed | passed | passed |
| Municipal Administration | D008 | `municipal.senior` | Senior | active | passed | passed | passed |
| Women and Child Development Department | D009 | `wcd001` | Duty | active | passed | passed | passed, by hand only |
| Women and Child Development Department | D009 | `wcd.supervisor` | Supervisor | active | passed | passed | passed, by hand only |
| Women and Child Development Department | D009 | `wcd.senior` | Senior | active | passed | passed | passed, by hand only |
| Social Justice Department | D010 | `social001` | Duty | active | passed | passed | passed |
| Social Justice Department | D010 | `social.supervisor` | Supervisor | active | passed | passed | passed |
| Social Justice Department | D010 | `social.senior` | Senior | active | passed | passed | passed |
| Education Department | D011 | `education001` | Duty | active | passed | passed | passed |
| Education Department | D011 | `education.supervisor` | Supervisor | active | passed | passed | passed |
| Education Department | D011 | `education.senior` | Senior | active | passed | passed | passed |
| Transport Department | D012 | `transport001` | Duty | active | passed | passed | passed |
| Transport Department | D012 | `transport.supervisor` | Supervisor | active | passed | passed | passed |
| Transport Department | D012 | `transport.senior` | Senior | active | passed | passed | passed |
| Agriculture Department | D013 | `agriculture001` | Duty | active | passed | passed | passed |
| Agriculture Department | D013 | `agriculture.supervisor` | Supervisor | active | passed | passed | passed |
| Agriculture Department | D013 | `agriculture.senior` | Senior | active | passed | passed | passed |
| Animal Husbandry Department | D014 | `animal001` | Duty | active | passed | passed | passed |
| Animal Husbandry Department | D014 | `animal.supervisor` | Supervisor | active | passed | passed | passed |
| Animal Husbandry Department | D014 | `animal.senior` | Senior | active | passed | passed | passed |
| Food and Civil Supplies Department | D015 | `food001` | Duty | active | passed | passed | passed |
| Food and Civil Supplies Department | D015 | `food.supervisor` | Supervisor | active | passed | passed | passed |
| Food and Civil Supplies Department | D015 | `food.senior` | Senior | active | passed | passed | passed |
| Police / Public Safety Liaison | D016 | `police001` | Duty | active | passed | passed | passed |
| Police / Public Safety Liaison | D016 | `police.supervisor` | Supervisor | active | passed | passed | passed |
| Police / Public Safety Liaison | D016 | `police.senior` | Senior | active | passed | passed | passed |
| District Women Support Cell | D017 | `women001` | Duty | active | passed | passed | passed |
| District Women Support Cell | D017 | `women.supervisor` | Supervisor | active | passed | passed | passed |
| District Women Support Cell | D017 | `women.senior` | Senior | active | passed | passed | passed |
| District Child Protection Unit | D018 | `child001` | Duty | active | passed | passed | passed |
| District Child Protection Unit | D018 | `child.supervisor` | Supervisor | active | passed | passed | passed |
| District Child Protection Unit | D018 | `child.senior` | Senior | active | passed | passed | passed |
| Disaster Management Cell | D019 | `disaster001` | Duty | active | passed | passed | passed |
| Disaster Management Cell | D019 | `disaster.supervisor` | Supervisor | active | passed | passed | passed |
| Disaster Management Cell | D019 | `disaster.senior` | Senior | active | passed | passed | passed |
| District Grievance Coordination Cell | D020 | `district001` | Duty | active | passed | passed | passed |
| District Grievance Coordination Cell | D020 | `district.supervisor` | Supervisor | active | passed | passed | passed |
| District Grievance Coordination Cell | D020 | `district.senior` | Senior | active | passed | passed | passed |
| Whole district | - | `nanded-admin` | Administrator | active | passed | passed | whole district |

## Routing

`backend/tests/test_departments.py` sends one complaint for each of the 30 policy categories through the real policy gate and assignment. For each it checks which of the 20 departments sees it.

- Every category reached the department named in the active policy file. Only that department, D020 and the administrator saw it. Another department was refused at the direct address.
- The classifier's answer is given in this test, so it measures routing, not how well the AI chooses a category.
- **D009 Women and Child Development has no category in the official policy file.** Women's safety goes to D017 and child protection to D018. `wcd001` therefore gets only complaints that somebody assigns to it. The policy file was not changed.

## The shared desk

All departments use one dashboard. The server takes the department from the signed-in account; a value sent by the browser is ignored. The top of the queue page shows:

- officer, department with ID, designation, jurisdiction, and the live status
- new, pending, assigned, in progress, overdue, due in 24 hours, high priority and completed complaints
- department tasks (ready, in progress, waiting), cases shared with other departments, citizen replies to read, photo evidence to check
- complaints resolved in the last 90 days, how many in time, and the average number of days

## Administrator

On **All tools, Officers** the administrator creates accounts, chooses department, level and talukas, switches accounts on and off, sets a new password, and sees the last sign-in and open work per person and per department. All of this is refused for other accounts by the server. Passwords are stored as hashes and are never shown.

## Repair on this computer

```
cd backend
.venv\Scripts\python.exe -m app.db.local_officers --check            tests all 60 accounts, changes nothing
.venv\Scripts\python.exe -m app.db.local_officers --reset water001   new random password for one account
```

`--reset` refuses accounts that the script did not create, such as `officer001`. For those, use the Officers page. The passwords are in `C:\Users\<you>\.pratisaad\officer_accounts.txt`, outside the project.
