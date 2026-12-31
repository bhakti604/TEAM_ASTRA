# Production deployment guide

Status: **prepared, not deployed.** No live address exists yet for this version. After the deployment, fill in:

| | Address |
|---|---|
| Website (Vercel) | not deployed yet |
| Backend (Render) | not deployed yet |
| Health check | `<backend address>/api/health` |

You need: this repository's `production` branch, a Render account with a payment card, and a Vercel account. All steps cost nothing until step 2.

## Cost per month

Prices from render.com and vercel.com, read on 31 December 2026, in US dollars before tax. Check them again before paying.

| | Demonstration: 512 MB | Real use: 2 GB |
|---|---|---|
| Backend server | 7.00 | 25.00 |
| Disk, 1 GB | 0.25 | 0.25 |
| Disk snapshots, 7 days | no extra price stated | no extra price stated |
| Outgoing traffic | 5 GB included, then 0.15 per GB | the same |
| Render workspace (Hobby) and 500 build minutes | 0 | 0 |
| Website on Vercel (Hobby) | 0 | 0 |
| **Total** | **7.25** | **25.25** |

Extra traffic for five officers working all day is estimated at 3 to 10 GB a month, about 0 to 1 dollar. Gemini, SMS and email are billed by their providers if you use them. 1 GB holds roughly 2,000 to 3,000 photos; each further GB costs 0.25.

The size is the line `plan:` in `render.yaml`: `0.5c-512mb` or `1c-2g`. The reasons are in [PRODUCTION_TEST_REPORT.md](PRODUCTION_TEST_REPORT.md).

## 1. Before you start

1. Make the hash of the administrator's password on your own computer, in `01_Source_Code/Backend` with its Python environment active: `python -m app.services.passwords hash`. Use a new password of at least 12 characters.
2. Replace any API key that has ever been in a shared file. Use only new keys here.
3. Choose the website's name on Vercel, for example `pratisaad-nanded`. Its address will be `https://pratisaad-nanded.vercel.app`.

## 2. Backend on Render (paid from here)

1. Sign in at dashboard.render.com and choose **New → Blueprint**.
2. Connect the repository `bhakti604/TEAM_ASTRA` and choose the branch **production**. Render finds `render.yaml`.
3. Enter the values it asks for: `CORS_ORIGINS` (the website address from step 1, with `https://` and no slash at the end), `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`, and `GOOGLE_API_KEY` if you want Gemini. The variables are explained in [PRODUCTION_ENVIRONMENT_VARIABLES.md](PRODUCTION_ENVIRONMENT_VARIABLES.md).
4. Check the price shown, then press **Apply**. The first build takes several minutes.
5. When the service is **Live**, open `<backend address>/api/health`. It must show `"status":"ok"`, `"production":true`, `"disk_attached":true`, and `"demo"` with both values `false`.
6. In **Environment**, copy the value of `IDENTITY_KEY` into a password manager. Never change it.

If the service does not start, its log names the setting that is wrong ("Not started, please correct the settings of this server").

## 3. Website on Vercel (free)

1. Sign in at vercel.com and choose **Add New → Project**. Import the same repository.
2. Set **Root Directory** to `01_Source_Code/Frontend`. The framework is detected as Next.js; leave the build settings as they are.
3. Add the variable `NEXT_PUBLIC_API_URL` with the backend address, without a slash at the end.
4. Deploy. Then open **Settings → Environments → Production → Branch Tracking**, set the branch to `production`, and deploy that branch again. Without this, Vercel publishes the submitted `main` branch.
5. If the address differs from the one in `CORS_ORIGINS`, correct `CORS_ORIGINS` on Render and save. The backend restarts.

## 4. First accounts

1. Open `<website>/officer/login` and sign in as the administrator.
2. Create officers under **Officers**. Each department that decides about photos needs two people, because nobody can accept a photo they uploaded.
3. For evaluators, create separate accounts with new passwords there, and switch them off after the evaluation. Never reuse passwords from a local test.

## 5. Check the live system

Follow the list in [PRODUCTION_TEST_REPORT.md](PRODUCTION_TEST_REPORT.md), with invented names only. It includes a restart: **Manual Deploy → Restart service**, then look for the same complaint and photo.

## Later updates

1. Push tested changes to `production`. The checks in **Actions** must be green.
2. In the service's **Shell**, run `ls /data/backups` and make sure a copy of today exists.
3. Render: **Manual Deploy → Deploy latest commit**. The service is unavailable for a short time, because a disk can belong to only one running server. Nothing deploys by itself.
4. Vercel builds the website when `production` changes.

**Database changes.** At start, the program creates missing tables and adds missing optional columns. It never deletes or rewrites data. A change that needs more than this must bring its own tested migration. The CSV files are loaded only into an empty database.

**Going back.** On Render, choose an earlier deployment and **Rollback**. The database stays as it is.

## Backups

- The program writes one checked copy of the database per day to `/data/backups` and keeps the newest 3.
- Render makes a snapshot of the whole disk every 24 hours and keeps it for 7 days. Restoring one also restores the photos, and loses everything newer.
- After restoring a snapshot, check the database in the service's **Shell**: `python -c "import sqlite3; print(sqlite3.connect('/data/pratisaad.db').execute('PRAGMA integrity_check').fetchone())"`. If the answer is not `ok`, stop the service from being used and put the newest copy from `/data/backups` in its place.
- Both live at Render. For real use, also download a copy regularly to a safe place.
