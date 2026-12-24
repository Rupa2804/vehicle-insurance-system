# Digital Motor Claims Platform

A vehicle insurance claims system with remote vehicle inspection. Customers file
a claim, photograph the damage with a guided checklist and meet a surveyor on a
video call. Surveyors record findings and submit reports, claims officers make
the decisions, and finance settles and pays. Every step is logged.

- **Backend:** FastAPI, SQLAlchemy 2, Alembic, PostgreSQL (Supabase)
- **Frontend:** React 19, TypeScript, Vite, React Query
- **Evidence storage:** Supabase Storage (private bucket, short-lived signed links)
- **Video:** LiveKit Cloud (tokens signed by the backend; calls are not recorded)
- **Hosting:** API on Render (Docker), web app on Vercel

## What it does

| Area | Summary |
| --- | --- |
| Claims | Filing with policy coverage checks (active policy, accident date in the policy period, amount within the limit). Statuses: `SUBMITTED → UNDER_REVIEW → APPROVED / REJECTED → SETTLED`, plus system-set `INSPECTION_PENDING` and `INFO_REQUESTED`. |
| Evidence | Photos, videos and PDFs go straight from the browser to private storage through one-time upload links, and are checked after upload (size, type, file signature). |
| Evidence requests | Officers and surveyors ask for specific photos. The claim waits in `INFO_REQUESTED` until the customer responds. |
| Self-inspection | A six-photo guided checklist (front, rear, left, right, odometer, close-up). It never approves a claim; a surveyor reviews it. |
| Video inspection | Officers request it and assign a surveyor with spare capacity. Only the customer and the assigned surveyor can join, from 15 minutes before the start time to 2 hours after. Calls are not recorded. |
| Physical inspection | Assigned directly, or created automatically when a surveyor reports that a physical inspection is required. |
| Reports and assessments | Surveyor findings become **draft** damage assessments. A claims officer approves the costs. |
| Approval rule | A claim can be approved only after a surveyor completes an inspection **and** an officer approves at least one assessment. Rejection requires a reason. |
| Settlement and payment | Figures default from the policy and the approved assessments. Payments can't exceed the amount outstanding. Full payment marks the claim `SETTLED`; a refund reverses that. |
| Audit and notifications | Every change is recorded on the claim's timeline, and the people involved get in-app notifications. Customers don't see internal entries. |
| Landing page | Public home page at `/` for signed-out visitors. |

## Roles

| Role | Can do |
| --- | --- |
| CUSTOMER | Own records only: file claims, upload evidence, self-inspect, answer evidence requests, join their video calls, follow the timeline. |
| AGENT | Help customers: profiles, vehicles, policies, accident reports, filing claims and uploading evidence for them. |
| CLAIMS_OFFICER | Review claims, request evidence, request and assign inspections, approve assessments, approve or reject claims. |
| SURVEYOR | Assigned work only: view evidence, run video calls, record findings, submit reports. **Cannot** approve or reject claims or approve costs. |
| FINANCE | Approved and settled claims only: settlements, payments, reports. No access to evidence. |
| MANAGER | Read-only oversight and reports. |
| ADMIN | User provisioning and administration. Can't join customers' video calls. |

Permissions are enforced by the API; hiding a button in the UI is never the
only protection. Each new endpoint lists its allowed roles explicitly, and a
test checks that every record ID in a URL has an ownership check.

## Repository layout

```text
vehicle-insurance-system/
├── backend/
│   ├── app/                 # FastAPI app: api → services → repositories → models
│   ├── alembic/             # Database migrations (0001 baseline → 0003)
│   ├── tests/               # pytest suite
│   ├── docs/                # API, data model, architecture, deployment
│   ├── Dockerfile           # Builds the frontend and the API into one image
│   └── docker-entrypoint.sh
├── frontend/
│   ├── src/                 # React app (pages, components, api, tests)
│   └── vercel.json
├── .env.example             # Template for the single project settings file
├── render.yaml              # Render blueprint for the API
└── README.md
```

## Run locally

You need Python 3.12 and Node.js 22.

**Settings.** The whole project uses one file, `.env` at the repository root.
The backend, migrations and the frontend all read it. Only variables starting
with `VITE_` reach the browser.

```powershell
Copy-Item .env.example .env      # then fill it in
```

Use a **development Supabase project**, not production. Its connection
string, storage keys and bucket all go in that one file. On a new, empty
project, create the tables once:

```powershell
Set-Location .\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
$env:MIGRATE_REMOTE = "1"; alembic upgrade head; Remove-Item Env:MIGRATE_REMOTE
python -m app.auth.create_admin  # first administrator
```

Then create the `claim-evidence` bucket with the SQL in
[backend/docs/deployment.md](backend/docs/deployment.md), section 2.

**API:**

```powershell
Set-Location .\backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Web app:**

```powershell
Set-Location .\frontend
npm ci
npm run dev                      # http://127.0.0.1:5173
```

Video calls need the LiveKit keys. Without them, everything else works, and
joining a call shows a clear "not configured" message (HTTP 503). The same
applies to uploads without the Supabase Storage keys.

## Tests

```powershell
# Backend: always point tests at an in-memory database, never at a real one.
Set-Location .\backend
$env:DATABASE_URL = "sqlite://"
$env:JWT_SECRET_KEY = "test-only-secret-key-not-for-production-000"
python -m pytest -q

# Frontend
Set-Location ..\frontend
npm test
npm run build
```

Tests replace Supabase Storage with an in-memory fake and sign LiveKit tokens
with a test secret, so no external service is called. On Windows, run
`npm test` from a terminal whose path starts with a capital `C:\`. From a
lowercase `c:\` path, Vitest loads itself twice and every test file fails.

## Database migrations

PostgreSQL schemas are managed with Alembic. As a safety guard, migrations
refuse to run against any non-SQLite database unless `MIGRATE_REMOTE=1` is set.

```powershell
Set-Location .\backend
$env:ALEMBIC_DATABASE_URL = "postgresql+psycopg://..."   # the target database
$env:MIGRATE_REMOTE = "1"
alembic upgrade head
```

**An existing production database must be stamped at the baseline first.**
Follow [backend/docs/deployment.md](backend/docs/deployment.md) step by step,
and do it on a staging copy before production.

## Documentation

| Document | Contents |
| --- | --- |
| [backend/docs/api-documentation.md](backend/docs/api-documentation.md) | Every endpoint, who can call it, status codes and the main flows |
| [backend/docs/database-contract.md](backend/docs/database-contract.md) | Tables, statuses, state transitions and data rules |
| [backend/docs/architecture.md](backend/docs/architecture.md) | Diagrams: system, upload flow, video flow, claim lifecycle |
| [backend/docs/deployment.md](backend/docs/deployment.md) | Supabase, LiveKit, Render and Vercel setup, and the production migration runbook |
| [backend/docs/implementation-status.md](backend/docs/implementation-status.md) | What's built and tested, known limitations, next steps |

Interactive API docs are served at `/docs` by the running API.

## Security notes

- The Supabase service-role key and the LiveKit API secret live only in the
  backend environment. The browser only ever receives short-lived signed
  upload/download links and per-room call tokens.
- The evidence bucket is private. Viewing links expire after 5 minutes and
  upload links after 10.
- Video calls are not recorded. Tokens never grant recording permission.
- Do not commit `.env`. It is git-ignored; only `.env.example` is tracked.
