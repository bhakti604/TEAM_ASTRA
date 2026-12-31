# Manual Testing Guide

About 25 minutes. Everything runs on this computer. For several problems in one message, the district border and grouping, use the [scenario guide](MANUAL_SCENARIO_TESTING_GUIDE.md).

## Before you start

1. Start the application from the project folder: `powershell -ExecutionPolicy Bypass -File scripts\dev.ps1`. Skip this if it is already running.
2. Create the officer accounts (safe to repeat):
   ```
   cd backend
   .venv\Scripts\python.exe -m app.db.local_officers
   ```
3. Open the passwords: `notepad $env:USERPROFILE\.pratisaad\officer_accounts.txt`. **Do not show this file on a projector.** It holds all 60 officer accounts, `officer001` included. The administrator is in `admin_credentials.txt` in the same folder.
4. Use one browser profile or private window per person. Two people in one window share a login.

Citizens: http://localhost:3000 · Officers: http://localhost:3000/officer/login

A demo adds complaints to your database. To go back afterwards, stop the backend and copy `backend\pratisaad.db` before you start.

## Demo 1: anonymous complaint (4 minutes)

1. Open the home page without signing in. Press **Report without giving your name**.
2. Point out "What we cannot hide", then press **Start an anonymous complaint**.
3. Copy the private code, tick the box and continue.
4. Write: `A man follows me every evening outside the college in Nanded and threatens me`. Answer the questions and send it.
5. Sign in as `water001`. The complaint is not there, and its address is refused.
6. Sign in as `women.senior`. The complaint is there, marked anonymous, with nobody's identity to open.
7. Send a reply. It appears on the citizen's page. Write back from the citizen's side.
8. Press **Leave quickly**. Open `/private` again and enter the code to return.

## Demo 2: confidential complaint (3 minutes)

1. Register a citizen with an invented name. Choose **Confidential**.
2. Write: `My name is Ramesh Patil. My manager in the office at Nanded harasses me every day. Call me on 9822012345`. Send it.
3. As `women001`, open the complaint. Name and number are hidden, and there is no button to open the identity.
4. As `women.senior`, press **Open the identity…**, choose a purpose and write a reason. The name appears and the opening is listed.
5. As the citizen, open the complaint. It says that the identity was opened, when and why.

## Demo 3: three departments (6 minutes)

1. As a citizen, write: `A water pipeline has burst near the school in Kinwat since 2 days, damaging the road and exposing an electrical cable`. Answer **No** to the danger question and send it.
2. Open the complaint. The bus journey lists three departments, and the road waits.
3. Open **Department tasks** in three windows as `water001`, `electricity001` and `pwd001`. Each sees one task. The road task has no Start button.
4. Finish the water task. The road still waits.
5. Finish the electricity task. **Complete** works only after ticking that the place is safe.
6. The road task becomes ready by itself in the third window. Finish it.
7. As `electricity.supervisor`, open **All tools, Coordination desk** and check the electricity work. Before this, the complaint cannot be resolved.
8. As the administrator, resolve the complaint. The citizen is asked whether it is fixed.

If policy V4 is active, some complaints also need a before and an after photo.

## Demo 4: deadlines and circular hand-offs (2 minutes)

1. In another complaint like demo 3, hand the road task to Sanitation as `pwd001`.
2. As `sanitation.supervisor`, hand it back. The system stops it.
3. As `district.senior`, open the coordination desk. It is under "Hand-offs that go in circles". Open it and decide the department.
4. For missed deadlines, use **Demo clock** under "Responsibility and history" on the complaint page.

## Demo 5: every department has its own desk (4 minutes)

1. Test all accounts at once: `cd backend`, then `.venv\Scripts\python.exe -m app.db.local_officers --check`. It should say `60 of 60 accounts are ready`.
2. Sign in as `water001`. The top of the page shows the name, Water Supply Department (D002), Duty officer, the talukas and the counts.
3. In other private windows sign in as `electricity001` and `water.supervisor`. Department and level change, the page stays the same.
4. As `water001`, open **Filters**. There is no choice of another department.
5. Copy the address of a sanitation complaint and open it as `water001`. It is refused.
6. As the administrator, open **All tools, Officers**. See the last sign-in and the open work. Press **Deactivate** once: nothing happens until you press again.
7. Under **Edit**, set a new password for a test officer. That officer is signed out at once. Afterwards the private file no longer fits for this account; `--check` tells you so.

## Demo 6: photo and optional location (6 minutes)

1. As a citizen, write: `There is a deep pothole on the road near the bank in Mahur since 3 days`.
2. Look at **Photo and place (optional)** on the ticket. Nothing has asked for your location yet.
3. Press **Use my current location (Optional)** and refuse in the browser. You read that sharing is optional, and **Yes, send it** still works.
4. To simulate a position: in Chrome press F12, open **More tools, Sensors** and choose **Location, Other**. Allow the location for the site.

   | Latitude, longitude | What you should see |
   |---|---|
   | 19.82, 77.93 | Mahur taluka. Press "Yes, use this location" |
   | 19.62, 78.20 | "Your complaint says Mahur taluka, but this position seems to be in Kinwat" |
   | 20.93, 77.75 | Outside Nanded district: it cannot be the complaint location, but you can enter Mahur by hand |

5. Add a photo taken with a phone that saves locations. You are asked whether its location may be used. Press **No, remove it**.
6. Send the complaint. Press **Remove my shared location** if you shared one.
7. As `pwd001`, open the complaint and look at **Location check**. Press **Record that I am at the site**: the distance appears.
8. Repeat with **Make it confidential** and **Make it anonymous**. The text explains what is kept: about 1 km, or nothing.

### On a phone

Browsers give a location only to `https` pages and to `localhost`. An address like `http://192.168.1.5:3000` shows "cannot share a location here", and the complaint still works. Use one of these:

- **USB:** switch on USB debugging, connect the phone, then run `adb reverse tcp:3000 tcp:3000` and `adb reverse tcp:8000 tcp:8000`. Open `http://localhost:3000` in Chrome on the phone.
- **Android app:** build it as described in [mobile/README.md](mobile/README.md). It asks for the location only after you press the button.

Check outdoors and indoors, with GPS off, with permission refused, in flight mode, and with **Take Photo**.

## Automatic tests

These use temporary data and never touch your database.

```
cd backend
.venv\Scripts\python.exe -m pytest
cd ..\frontend
npm run build
cd ..
backend\.venv\Scripts\python.exe -m pytest e2e
```

For both of the judges' concerns only: `backend\.venv\Scripts\python.exe -m pytest e2e/test_judges.py`

## If something does not work

| Problem | Solution |
|---|---|
| "Wrong username or password" | Copy the password again. After several wrong tries, wait 15 minutes |
| "This account is switched off" | As the administrator, open **Officers** and press **Activate** |
| Lost password | Run `local_officers` with `--reset USERNAME`. `--rotate` changes all of them |
| "This phone or browser cannot share a location here" | The page is not on `https` or `localhost`. See "On a phone" |
| An officer sees no complaints | Check the department. New sensitive complaints go to the specialist departments |
| The task belongs to somebody else | It went to the officer with the least work. Sign in as that person, or let the supervisor reassign it |
