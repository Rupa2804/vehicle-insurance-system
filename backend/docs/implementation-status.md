# Implementation status

The status of the digital claims upgrade on the `feature/digital-claims-upgrade`
branch.

## Built and tested

All of the following is covered by automated tests (pytest for the API,
Vitest for the web app). Supabase Storage is replaced by an in-memory fake,
and LiveKit tokens are signed with a test secret and decoded in the tests.

| Area | What's covered |
| --- | --- |
| Integrity fixes | `claims.customer_id`, foreign keys on settlements, payments and repair estimates, transaction rollback, payment limits, settlement status rules. |
| Audit and notifications | Events for every claim, inspection, assessment, settlement and payment change. Internal events hidden from customers. Notifications scoped to their recipient. |
| Evidence | Upload, confirm and file-signature checks. Size, type and count limits. Viewing links. Soft delete with locking. Closed-claim and closed-inspection refusals. Cross-customer and unassigned-surveyor access returns 404. |
| Evidence requests | `INFO_REQUESTED` and restoring the earlier status. Required angles. Cancel. |
| Self-inspection | Six-angle checklist. Submit needs all angles. No automatic approval. Surveyor review required. |
| Video inspection | Request, assign with capacity check, schedule, join window, participant-only tokens (no admin, no officer), no recording grant, end and cancel. |
| Reports | Findings, draft assessments, `COMPLETED` / `REFERRED` with automatic physical request, capacity release. |
| Approval rule | A completed surveyor inspection plus an approved assessment are needed. Rejection needs a reason. |
| Permissions | A test walks every API route: each ID in a path has an ownership check, each new route has an explicit role list, and the role matrix holds. |
| Web app | Landing page, claim page, upload flow, self-inspection checklist, date handling (UTC). Production build passes. |
| Migrations | `0001 → 0003` upgrade on a fresh database matches the models (`alembic check`). |
| Docker image | Builds from the repository root. On start-up with `RUN_MIGRATIONS=1` it applies `0001 → 0003`. The health check reports healthy, `/` serves the web app, and the image contains no `.env` files. |
| One-service hosting | When the API serves the built web app (Render, Docker), every page address opens the app on a direct visit or refresh, and the app's `/api/...` calls reach the API with the same permissions. Sign-up and sign-in were checked in the running container. |

## Not yet verified

- **Real Supabase Storage and LiveKit.** No test has run against a real
  bucket or a real video room. Do this on staging (see
  [deployment.md](deployment.md), step 6) before production.
- **Production database migration.** Not run. It needs the staging rehearsal
  in [deployment.md](deployment.md) and your go-ahead.

## Known limitations

- **Abandoned uploads.** If a browser gets an upload link and never confirms,
  the record stays `PENDING_UPLOAD`, and a file may be left in the bucket. A
  scheduled clean-up job is a good next step.
- **Video rooms.** Ending a session in the app doesn't close the LiveKit room
  through LiveKit's server API. The room closes when it's empty, and tokens
  expire after 15 minutes.
- **Notifications** are in-app only. The web app checks for new ones every
  60 seconds. There's no email or SMS.
- **Recording** isn't implemented. `recording_enabled` and
  `customer_consent_at` are reserved for a later version with explicit
  consent and a retention policy.
- **Video page size.** The video call page is about 750 KB of JavaScript. It
  loads only when someone opens a call.
- **MongoDB** settings remain in `render.yaml` and the settings file but
  aren't used.
- **ER-diagram.png** shows the original schema. The current model is in
  [database-contract.md](database-contract.md).
