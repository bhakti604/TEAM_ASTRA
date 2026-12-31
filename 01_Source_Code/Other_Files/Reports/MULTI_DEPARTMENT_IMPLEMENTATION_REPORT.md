# Multi-Department Implementation Report

30 December 2026. Local version, not deployed.

All 20 departments now have their own logins at three levels. A complaint that needs several departments stays one complaint with one number, split into linked tasks.

## Accounts

`python -m app.db.local_officers` creates what is missing and never changes an existing account. It refuses to run on a server.

| Dept. | Duty officer | Supervisor | Senior officer |
|---|---|---|---|
| D001 Public works | `pwd001` | `pwd.supervisor` | `pwd.senior` |
| D002 Water supply | `water001` | `water.supervisor` | `water.senior` |
| D003 Sanitation | `officer001` | `sanitation.supervisor` | `sanitation.senior` |
| D004 Health | `health001` | `health.supervisor` | `health.senior` |
| D005 Electricity | `electricity001` | `electricity.supervisor` | `electricity.senior` |
| D006 Revenue | `revenue001` | `revenue.supervisor` | `revenue.senior` |
| D007 Rural | `rural001` | `rural.supervisor` | `rural.senior` |
| D008 Municipal | `municipal001` | `municipal.supervisor` | `municipal.senior` |
| D009 WCD | `wcd001` | `wcd.supervisor` | `wcd.senior` |
| D010 Social | `social001` | `social.supervisor` | `social.senior` |
| D011 Education | `education001` | `education.supervisor` | `education.senior` |
| D012 Transport | `transport001` | `transport.supervisor` | `transport.senior` |
| D013 Agriculture | `agriculture001` | `agriculture.supervisor` | `agriculture.senior` |
| D014 Animal husbandry | `animal001` | `animal.supervisor` | `animal.senior` |
| D015 Food | `food001` | `food.supervisor` | `food.senior` |
| D016 Police | `police001` | `police.supervisor` | `police.senior` |
| D017 Women's support | `women001` | `women.supervisor` | `women.senior` |
| D018 Child protection | `child001` | `child.supervisor` | `child.senior` |
| D019 Disaster | `disaster001` | `disaster.supervisor` | `disaster.senior` |
| D020 District coordination | `district001` | `district.supervisor` | `district.senior` |

Each password is random and different. They are in one file outside the project, `C:\Users\<you>\.pratisaad\officer_accounts.txt`, readable only by your Windows account. The program never prints them. `officer001` existed before and keeps its own password, so it is not in the file. `--rotate` makes new passwords for the created accounts.

The senior officers of D016, D017, D018 and D020 may open a protected identity, with a written reason. Every permission is in [OFFICER_ROLE_PERMISSION_MATRIX.md](OFFICER_ROLE_PERMISSION_MATRIX.md).

## One complaint, several departments

Example: "A water pipeline has burst near the school, damaging the road and exposing an electrical cable."

| Task | Department | Can start |
|---|---|---|
| Switch off and make the cable safe (critical) | D005 | At once |
| Repair the water pipe | D002 | At once |
| Repair the road surface | D001 | After both are finished and the place is declared safe |

- The plan is made automatically when a danger and another department are involved. Other multi-department complaints get a suggested plan that an officer approves.
- Each task has a number, complaint, department, officer, description, priority, deadline, order, status, progress, photos, check, escalation and full history.
- A department with only a task sees its work and the place, not the citizen's words.
- The electricity officer must confirm on site that the place is safe. A second person checks this work before the complaint can be resolved.
- The complaint cannot be resolved while a required task is open.
- A task sent from A to B and back to A without work is stopped. A senior officer decides who does it.
- A missed task deadline goes to the supervisor, and 24 hours later to the senior officer. Each step happens once.
- The same task cannot be created twice. Every reassignment needs a reason and stays in the history.

## Screens

- **Coordination desk** (`/officer/desk`): late, disputed and escalated complaints, work to check, circular hand-offs and each officer's load. The district view adds complaints shared by several departments and a deadline table per department.
- **Department tasks**: safety confirmation, questions, help from another department, photos, reassignment, checking and history.
- **Officers**: level, area, password reset, identity permission, and a table of departments without an officer at some level.
- **Citizen's bus journey**: what each department does, what is finished, what waits and why, and the expected date. No officer names.

Updates appear by themselves. In the browser test, the road officer saw the task become ready within the 8-second limit without touching the page.

## Tests

| Check | Result |
|---|---|
| Backend, complete | 949 passed |
| Browser, complete, on the final build | 91 passed, in two groups run side by side |
| Type check, lint, production build | clean |

New browser tests are in `e2e/test_judges.py`: private reporting (2), department isolation, three departments on one complaint, missed deadlines and circular hand-offs, leak check, and changing to anonymous. The tests of the seven extensions are part of the totals.

## Changes to existing behaviour

- A duty officer can no longer accept their own photo evidence. A supervisor, senior officer, coordinator or administrator decides. One older test was changed for this.
- A duty officer can no longer change a task given to a colleague.
- The database only gained tables and optional columns. Existing complaints and accounts were not changed.

## Limits

- Tasks are recognised by rules, for seven kinds of work: pipe, drain, road, streetlight, tree, waste and electrical danger. Other work is added by hand.
- Personal complaints, such as harassment, never create automatic tasks for other departments.
- "Safe" is an officer's statement and a second person's check. The system cannot measure it.
- Departments are changed through the policy files, not typed in by hand.
- Live updates need one backend process.
- Nothing was tested on Render or Vercel.
