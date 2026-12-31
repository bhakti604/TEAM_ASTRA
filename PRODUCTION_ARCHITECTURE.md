# Production architecture

Status: **prepared, not deployed.** This describes the `production` branch.

```mermaid
flowchart LR
  C[Citizen's browser] --> V
  O[Officer's browser] --> V
  V["Vercel (free)<br/>Next.js website"]
  C -- "HTTPS + live updates" --> R
  O -- "HTTPS + live updates" --> R
  subgraph Render
    R["One web service, one process<br/>FastAPI, 8 agents, scheduler"]
    D[("Disk /data<br/>database, photos, daily copies")]
    R --- D
  end
  R -. "optional" .-> G[Google Gemini]
  R -. "optional, otherwise simulated" .-> M[Email, SMS, WhatsApp, department webhooks]
```

| Part | Where | Notes |
|---|---|---|
| Website | Vercel, folder `01_Source_Code/Frontend` | Citizen app, officer desk and administrator pages. Holds no data |
| Backend | Render web service, Docker, region Singapore | One instance with one process. Request limits, locks and live updates are kept in memory, so it must not be scaled to several instances |
| Database | SQLite file `/data/pratisaad.db` | Tables are created at the first start. The supplied departments, categories and 800 historical cases are loaded only when the database is empty |
| Photos | `/data/uploads` | Metadata removed. Original photos of confidential complaints are encrypted |
| Background work | Inside the backend | Deadlines, escalation, reminders and unfinished submissions every 5 minutes; database copy once a day |
| Sign-in | Inside the backend | Signed sessions; passwords stored as scrypt hashes; the server checks role, department and level on every request |
| Gemini | Optional | Private and sensitive complaints are never sent to it |

## Why one server with a disk

The application was built and tested with SQLite. "Ask the district", the append-only triggers and the database views need it. Moving to PostgreSQL would mean new code and new tests. The price of this choice is one instance only, and a short interruption at every deployment.

## Protection on the live server

- The administrator's demonstration tools that edit an audit row, move the clock or replay the Monsoon drill answer 403 and are hidden.
- The database itself refuses to change or delete rows of the audit log, the security log, identity access and task updates.
- Nobody can accept a photo they uploaded; a mirrored copy of a stored photo is reported as suspicious.
- Building names are hidden in private complaints, and in ordinary ones when they describe somebody's home.
- The server process runs as an ordinary user, not as root.
