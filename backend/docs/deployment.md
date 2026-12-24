# Deployment guide

The API runs on Render as a Docker service (`render.yaml`, `backend/Dockerfile`).
The web app runs on Vercel. PostgreSQL and evidence storage are on Supabase, and
video calls use LiveKit Cloud.

Do everything on a **staging** setup first: a separate Supabase project, a
separate LiveKit project and a separate Render service. Only then repeat it
for production.

## 1. Environment variables

Set these on the Render service (**Environment** tab). Values marked secret
must never appear in the frontend, in Git, or in logs.

| Variable | Secret | Value |
| --- | :---: | --- |
| `DATABASE_URL` | yes | Supabase connection string in SQLAlchemy form: `postgresql+psycopg://USER:PASSWORD@HOST:PORT/postgres`. Use the pooler string from **Project Settings → Database**. |
| `JWT_SECRET_KEY` | yes | Long random value: `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Changing it signs everyone out. |
| `CORS_ORIGINS` | no | Comma-separated web app origins, e.g. `https://your-app.vercel.app`. |
| `SUPABASE_URL` | no | `https://<project-ref>.supabase.co` |
| `SUPABASE_SERVICE_ROLE_KEY` | **yes** | **Project Settings → API → service_role**. Backend only. |
| `SUPABASE_EVIDENCE_BUCKET` | no | `claim-evidence` |
| `LIVEKIT_URL` | no | `wss://<project>.livekit.cloud` |
| `LIVEKIT_API_KEY` | yes | From the LiveKit project's **Settings → Keys** |
| `LIVEKIT_API_SECRET` | **yes** | Same place. Backend only. |
| `RUN_MIGRATIONS` | no | `0` until step 4 is complete; see below. |

`MONGODB_URL` and `MONGODB_DATABASE` are still listed in `render.yaml` but the
application doesn't use MongoDB.

On **Vercel** (web app project), set `VITE_API_BASE_URL` to the Render
service URL, e.g. `https://vehicle-insurance-system.onrender.com`. This is
public by design; don't put secrets in any `VITE_` variable.

## 2. Supabase Storage bucket

Create a **private** bucket for evidence. In the Supabase SQL editor:

```sql
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
  'claim-evidence',
  'claim-evidence',
  false,                       -- private: files open only through signed links
  52428800,                    -- 50 MB, the largest allowed file (videos); the free plan's cap
  array['image/jpeg','image/png','image/webp','image/heic',
        'video/mp4','video/quicktime','application/pdf']
);
```

No storage policies are needed. The backend creates signed upload and download
links with the service-role key, and anonymous users can't read or list the
bucket. Files are stored as `claims/<claim_id>/<random>.<ext>`, so nothing a
user types ends up in a path.

The API also enforces per-type limits: photos 10 MB, videos 50 MB, PDFs
15 MB, and 60 files per claim. After each upload it re-checks the file's size,
type and first bytes, and deletes anything that doesn't match.

## 3. LiveKit Cloud

1. Create a project at cloud.livekit.io (the Build plan is enough to start).
2. Copy the WebSocket URL, API key and API secret into the Render variables above.
3. Leave recording (Egress) **off**. The application never requests recording,
   and its tokens don't grant it.

Tokens last 15 minutes and allow one person to join one room. They are issued
only to the claim's customer and the assigned surveyor, from 15 minutes before
the call's start time until 2 hours after it.

## 4. Database migration (one time, staging first)

### Why this is needed

Until now the API created tables itself on start-up. It no longer does that on
PostgreSQL: the schema is managed by Alembic. The existing production tables
match migration `0001` (the baseline), so the database is first **stamped** as
being at `0001`, then upgraded:

| Migration | What it changes |
| --- | --- |
| `0002` | Adds `claims.customer_id` (filled in from each claim's policy, then made required), `surveyors.max_active_inspections` (default 5), and foreign keys on settlements, payments and repair estimates. It stops with a clear error, before changing anything, if any row points at a record that doesn't exist. |
| `0003` | New tables: evidence, evidence requests, video sessions, inspection findings, claim events and notifications. New inspection columns (type, schedule, report). Assessment links. It also writes one "history starts" event per existing claim. |

New code requires the new schema, and old code can't create claims on the new
schema (it doesn't fill `customer_id`). Plan a short maintenance window:
migrate, then deploy straight away.

### Steps

Run these from your own computer in `backend/` with the virtual environment
active. `ALEMBIC_DATABASE_URL` overrides `.env`, so double-check which
database it points at before each command.

1. **Back up.** In Supabase, check **Database → Backups**, or take a dump:
   `pg_dump --no-owner --format=custom "<connection string>" -f before-upgrade.dump`
2. **Rehearse on staging.** Restore that dump into the staging Supabase project,
   then:

   ```powershell
   $env:ALEMBIC_DATABASE_URL = "<staging connection string, postgresql+psycopg://...>"
   $env:MIGRATE_REMOTE = "1"
   alembic current            # expect: nothing (no version table yet)
   alembic stamp 0001         # record that the existing tables are the baseline
   alembic upgrade head       # apply 0002 and 0003
   alembic check              # expect: "No new upgrade operations detected."
   ```

   Then deploy the new code to the staging Render service, with the staging
   variables, and work through the checks in step 6.
3. **Production.** Suspend the Render service (or accept a few minutes of
   errors). Run the same four commands against the production connection
   string, resume the service, and deploy the new image.
4. **From now on,** set `RUN_MIGRATIONS=1` on Render if you want future
   migrations applied automatically when the container starts. If a migration
   fails, the container stops instead of running against a half-upgraded
   database.

### If something goes wrong

- `0002` stops with "Migration 0002 stopped; fix these rows first: <table>: N
  orphan row(s)": fix or remove those rows, then
  run `alembic upgrade head` again. Nothing was changed.
- To roll back the schema: `alembic downgrade 0001`, then redeploy the previous
  release. This drops the new tables and their data (evidence records,
  notifications, history). Files in Storage are not deleted. Restoring the
  backup is the cleaner option.
- `alembic stamp 0001` against the wrong database is harmless on its own (it
  only writes the version table). `upgrade` is the step that changes data.

A brand-new, empty database doesn't need the stamp: `alembic upgrade head`
builds everything from `0001`.

## 5. Deploy

- **API (Render):** push the branch. The blueprint in `render.yaml` builds
  `backend/Dockerfile` from the repository root. The image includes the built
  web app, the migrations and `docker-entrypoint.sh`. Health check:
  `/health/ready`, which also checks the database. To build and run it locally:

  ```powershell
  docker build -f backend/Dockerfile -t claims-platform .
  docker run --rm -p 8000:8000 --env-file .env claims-platform
  ```

- **Web app (Vercel):** build command `npm run build`, output `dist`, root
  `frontend/`, and `VITE_API_BASE_URL` set as in step 1. Add the Vercel URL
  to `CORS_ORIGINS` on Render.
- **First administrator:** run `python -m app.auth.create_admin` from your own
  computer with `DATABASE_URL` pointing at the database. Don't expose an
  endpoint for this.

## 6. Checks after deploying

1. `GET /health/ready` returns `{"status": "ready"}`.
2. Signed out, `/` shows the landing page.
3. As a customer: file a claim, start a self-inspection, upload a photo from a
   phone, confirm it appears, and open it (the link should expire after a few
   minutes).
4. As an officer: request evidence (the claim shows `Info Requested`), then
   request a video inspection with a surveyor and a start time.
5. As the customer and the surveyor, on two devices: join the call within the
   window. Check that an officer gets no Join button.
6. As the surveyor: add findings and submit the report. Draft assessments
   appear. As the officer: approve one, then approve the claim.
7. As finance: create the settlement and process a payment. The claim becomes
   `Settled`, and the customer sees each step in the timeline and in their
   notifications.
