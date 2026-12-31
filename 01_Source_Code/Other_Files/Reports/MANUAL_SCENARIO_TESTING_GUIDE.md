# Manual test: several problems, district border, grouping

About 15 minutes, on this computer.

## Before you start

1. Start the app from the project folder: `powershell -ExecutionPolicy Bypass -File scripts\dev.ps1`. Skip this if it is running.
2. Use one browser profile or private window per person: citizen A, citizen B, officer.
3. Officer passwords are in `C:\Users\<you>\.pratisaad\officer_accounts.txt`. **Do not show that file on a projector.**
4. The tests add complaints to your database. To go back afterwards, stop the backend and copy `backend\pratisaad.db` first.

Citizens: http://localhost:3000 · Officers: http://localhost:3000/officer/login

## 1. Garbage and harassment in one message (4 minutes)

1. Sign in as `officer001` (Sanitation) and leave the queue open.
2. As citizen A, write: `In Mahur a dustbin is overflowing, and a woman is also being harassed.`
3. Check: the 112 advice, two numbered concerns, and "Leave quickly".
4. Press **Continue with both**, then **Ask for private help**, answer the danger question and send it. Note the first number.
5. Press **Continue** on the next card, answer what is asked, and send it. Note the second number.
6. The officer sees only the second one. Search for the first number: nothing.
7. Sign in as `women.senior`: only the first one is there, marked confidential.

## 2. One incident, several departments (2 minutes)

1. Write: `A water pipeline has burst near a school in Kinwat, damaging the road and exposing an electrical cable.`
2. Check: **one** number. The tracking page shows water, electricity and road; the road waits.

## 3. One problem, several things to do (1 minute)

1. Write: `The dustbin is overflowing and because of this the surrounding road is filled with garbage near Umri bus stand.`
2. The officer's case page lists: empty the bin, remove the garbage, check the place.

## 4. Separate or unclear (2 minutes)

| Write | Expect |
|---|---|
| `The streetlight near my house is not working and there is no water supply in my village.` | Two concerns, each asked and confirmed on its own |
| `Water is leaking and the road is damaged near the school in Loha` | "Because of the same incident, or separate problems?" |

## 5. Only Nanded district (3 minutes)

| Write | Expect |
|---|---|
| `Garbage is not collected in Amravati city.` | Outside the service area; no number |
| then **Find the right service** | Two official links |
| then **Correct location**, `Itwara, Nanded` | The complaint goes on |
| `I live in Amravati, but the road near Mahur bus stand is damaged.` | Accepted |
| `Garbage is not collected in Ram Nagar.` | "Is this Ram Nagar in Nanded district?" |
| `अमरावती शहरात कचरा उचलला जात नाही` | The same answer in Marathi, if the app is set to Marathi |

## 6. Two citizens, one incident (4 minutes)

1. Sign in as the administrator and open **Groups**.
2. Citizen A: `The dustbin near Bhokar bus stand is overflowing.` Send it and add a photo.
3. Citizen B: `The road near Bhokar bus stand is covered with trash because the nearby dustbin is overflowing.`
4. Citizen B sees "A similar problem has already been reported" with four choices. Press **Submit my report**, send it and add a different photo.
5. Without reloading, Groups shows one group with both numbers, the reason, three pieces of work and both photos.
6. Press **Confirm group**. "Resolve all" stays closed until every piece of work is ticked.
7. Write as citizen A: `The dustbin near Bhokar government hospital is overflowing.` It does **not** join the group.
8. Write: `The dustbin is overflowing in Bhokar.` It appears under **Possible groups**. Try **Keep separate**.

## 7. Automatic tests

```
cd backend
.venv\Scripts\python.exe -m pytest tests\test_multi_issue.py tests\test_jurisdiction.py tests\test_grouping.py
.venv\Scripts\python.exe -m eval.scenario_eval
.venv\Scripts\python.exe -m eval.scenario_eval --cases scenario_fresh.json
```

Browser tests, from the project folder (they use a temporary database and other ports):

```
cd frontend
npm run build
cd ..
backend\.venv\Scripts\python.exe -m pytest e2e\test_improvements.py
```

With a Gemini key in `backend\.env`, `--live` measures the live model. Without a key it stops instead of showing offline numbers as live ones.
