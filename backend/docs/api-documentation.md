# Digital Motor Claims API

The application exposes interactive OpenAPI documentation at `/docs` and its
schema at `/openapi.json`.

## Authentication and role access

| Method and path | Access | Success |
| --- | --- | ---: |
| `POST /auth/register` | Public; CUSTOMER role only | 201 |
| `POST /auth/login` | Public | 200 |
| `GET /auth/me` | Any authenticated user | 200 |
| `GET /auth/users` | ADMIN | 200 |
| `POST /auth/users` | ADMIN | 201 |

Use the returned `access_token` as `Authorization: Bearer <token>` on protected
resource requests. Public registration creates a CUSTOMER account and its
linked customer profile atomically, and returns a token so the customer is
signed in immediately. Employee and privileged roles are still provisioned
only by an administrator. Login requires the account's assigned role; the
server rejects a role mismatch and uses the database account as the source of
permissions. Customers can use `POST /auth/register` in Swagger UI or the
customer signup form. `POST /customers/` remains available to authenticated
AGENT and ADMIN users. Supplying an `initial_password` that meets the password
policy creates a linked CUSTOMER login at the same email; without it, the
endpoint creates only a profile. Agents should share the initial password
securely. An AGENT may also set `initial_password` through
`PATCH /customers/{customer_id}` to provision a login for an existing profile
that has no linked account; an existing login cannot be overwritten this way.
New passwords must be 12–128 characters and contain at least one letter and
one digit. Customer and surveyor mobile numbers, when supplied, must be
exactly 10 digits.
`SURVEYOR` accounts must link to a surveyor record; CUSTOMER and SURVEYOR
requests are limited to their ownership or assignment scope. Browser clients
must use an origin listed in the comma-separated `CORS_ORIGINS` setting.

| Role | Resource permissions |
| --- | --- |
| CUSTOMER | Own customer profile and related records; report own accidents, submit claims, upload evidence, complete self-inspections, answer evidence requests, join their own video inspections, and track claim/settlement/payment status. |
| AGENT | Manage customer profiles, vehicles, policies, and accident reports; assist with claim submission, evidence upload and self-inspection. |
| CLAIMS_OFFICER | Review and decide claims, request evidence, request and assign inspections, and approve damage assessments; cannot create user accounts or surveyor profiles. |
| SURVEYOR | Read assigned claims and inspections, view their evidence, request evidence, run video inspections, record findings and submit reports; cannot approve or reject claims or approve assessment costs. |
| FINANCE | Read approved claims, manage settlements only for approved claims, process payments, and read financial reports. No access to evidence or inspection findings. |
| MANAGER | Read-only operational and financial oversight, with access to reports and no user provisioning. |
| ADMIN | All API operations and user provisioning, except joining video calls (only the customer and the assigned surveyor can get a call token). |

To provision a surveyor, an administrator first creates a surveyor profile with
`POST /surveyors/`, then creates a `SURVEYOR` account with the returned
`surveyor_id` using `POST /auth/users`. The UI provides the available profiles
as a selector when creating a surveyor account.

## Endpoints and success status codes

| Resource | Method and path | Success |
| --- | --- | ---: |
| Health | `GET /` | 200 |
| Health | `GET /health` | 200 |
| Readiness | `GET /health/ready` | 200 when the database is reachable |
| Authentication | `POST /auth/register` | 201 |
| Authentication | `POST /auth/login` | 200 |
| Customers | `POST /customers/` | 201 |
| Customers | `GET /customers/` | 200 |
| Customers | `GET /customers/{customer_id}` | 200 |
| Customers | `PATCH /customers/{customer_id}` | 200 |
| Vehicles | `POST /vehicles/` | 201 |
| Vehicles | `GET /vehicles/` | 200 |
| Vehicles | `GET /vehicles/{vehicle_id}` | 200 |
| Vehicles | `PATCH /vehicles/{vehicle_id}` | 200 |
| Policies | `POST /policies/` | 201 |
| Policies | `GET /policies/` | 200 |
| Policies | `GET /policies/{policy_id}` | 200 |
| Policies | `PATCH /policies/{policy_id}` | 200 |
| Accidents | `POST /accidents/` | 201 |
| Accidents | `GET /accidents/` | 200 |
| Accidents | `GET /accidents/{accident_id}` | 200 |
| Accidents | `PATCH /accidents/{accident_id}` | 200 |
| Accidents | `DELETE /accidents/{accident_id}` | 200 |
| Claims | `POST /claims/` | 201 |
| Claims | `GET /claims/` | 200 |
| Claims | `GET /claims/{claim_id}` | 200 |
| Claims | `PATCH /claims/{claim_id}` | 200 |
| Claims | `PATCH /claims/{claim_id}/status` | 200 |
| Claims | `DELETE /claims/{claim_id}` | 200 |
| Surveyors | `POST /surveyors/` | 201 |
| Surveyors | `GET /surveyors/` | 200 |
| Surveyors | `GET /surveyors/{surveyor_id}` | 200 |
| Surveyors | `PATCH /surveyors/{surveyor_id}` | 200 |
| Surveyors | `DELETE /surveyors/{surveyor_id}` | 200 |
| Inspections | `POST /inspections/` | 201 |
| Inspections | `GET /inspections/` | 200 |
| Inspections | `GET /inspections/{inspection_id}` | 200 |
| Inspections | `GET /inspections/claim/{claim_id}` | 200 |
| Inspections | `PATCH /inspections/{inspection_id}` | 200 |
| Inspections | `DELETE /inspections/{inspection_id}` | 200 |
| Damage assessments | `POST /damage-assessments/` | 201 |
| Damage assessments | `GET /damage-assessments/` | 200 |
| Damage assessments | `GET /damage-assessments/{assessment_id}` | 200 |
| Damage assessments | `GET /damage-assessments/claim/{claim_id}` | 200 |
| Damage assessments | `PATCH /damage-assessments/{assessment_id}` | 200 |
| Damage assessments | `POST /damage-assessments/{assessment_id}/approve` | 200 |
| Damage assessments | `DELETE /damage-assessments/{assessment_id}` | 200 |
| Settlements | `POST /settlements/` | 201 |
| Settlements | `GET /settlements/{settlement_id}` | 200 |
| Settlements | `GET /settlements/claim/{claim_id}` | 200 |
| Settlements | `PUT /settlements/{settlement_id}` | 200 |
| Settlements | `DELETE /settlements/{settlement_id}` | 200 |
| Payments | `POST /payments/` | 201 |
| Payments | `GET /payments/{payment_id}` | 200 |
| Payments | `GET /payments/settlement/{settlement_id}` | 200 |
| Payments | `POST /payments/{payment_id}/process` | 200 |
| Payments | `POST /payments/{payment_id}/fail` | 200 |
| Payments | `POST /payments/{payment_id}/refund` | 200 |
| Payments | `DELETE /payments/{payment_id}` | 200 |
| Reports | `GET /reports/settlements/summary` | 200 |
| Reports | `GET /reports/settlements/status` | 200 |
| Reports | `GET /reports/payments/summary` | 200 |
| Reports | `GET /reports/payments/status` | 200 |

### Digital claims endpoints

Each of these lists its allowed roles explicitly in `EXPLICIT_OPERATIONS`
(`app/auth/permissions.py`). ADMIN may call all of them except the video
token. Every ID in the path is also checked against the caller's scope: a
customer's own claims, or a surveyor's assigned claims. A record outside that
scope returns 404.

| Resource | Method and path | Roles | Success |
| --- | --- | --- | ---: |
| Timeline | `GET /claims/{claim_id}/timeline` | CUSTOMER, AGENT, CLAIMS_OFFICER, SURVEYOR, FINANCE, MANAGER | 200 |
| Notifications | `GET /notifications/` | Everyone (own only) | 200 |
| Notifications | `GET /notifications/unread-count` | Everyone (own only) | 200 |
| Notifications | `POST /notifications/{notification_id}/read` | Everyone (own only) | 200 |
| Notifications | `POST /notifications/read-all` | Everyone (own only) | 200 |
| Evidence | `POST /claims/{claim_id}/evidence/upload-url` | CUSTOMER, AGENT, SURVEYOR | 201 |
| Evidence | `POST /claims/{claim_id}/evidence/{evidence_id}/confirm` | Uploader | 200 |
| Evidence | `GET /claims/{claim_id}/evidence` | CUSTOMER, AGENT, CLAIMS_OFFICER, SURVEYOR, MANAGER | 200 |
| Evidence | `GET /claims/{claim_id}/evidence/{evidence_id}/url` | same as above | 200 |
| Evidence | `DELETE /claims/{claim_id}/evidence/{evidence_id}` | Uploader (or ADMIN) | 200 |
| Evidence requests | `POST /claims/{claim_id}/evidence-requests` | CLAIMS_OFFICER, SURVEYOR | 201 |
| Evidence requests | `GET /claims/{claim_id}/evidence-requests` | CUSTOMER, AGENT, CLAIMS_OFFICER, SURVEYOR, MANAGER | 200 |
| Evidence requests | `POST /evidence-requests/{request_id}/fulfil` | CUSTOMER | 200 |
| Evidence requests | `POST /evidence-requests/{request_id}/cancel` | CLAIMS_OFFICER, SURVEYOR | 200 |
| Self-inspection | `POST /claims/{claim_id}/self-inspection` | CUSTOMER, AGENT | 201 new, 200 existing |
| Self-inspection | `GET /inspections/{inspection_id}/checklist` | CUSTOMER, AGENT, CLAIMS_OFFICER, SURVEYOR, MANAGER | 200 |
| Self-inspection | `POST /inspections/{inspection_id}/submit` | CUSTOMER, AGENT | 200 |
| Inspections | `POST /claims/{claim_id}/remote-inspection-requests` | CLAIMS_OFFICER | 201 |
| Inspections | `POST /inspections/{inspection_id}/assign` | CLAIMS_OFFICER | 200 |
| Findings | `GET /inspections/{inspection_id}/findings` | CLAIMS_OFFICER, SURVEYOR, MANAGER | 200 |
| Findings | `POST /inspections/{inspection_id}/findings` | SURVEYOR | 201 |
| Findings | `PATCH /inspections/{inspection_id}/findings/{finding_id}` | SURVEYOR | 200 |
| Findings | `DELETE /inspections/{inspection_id}/findings/{finding_id}` | SURVEYOR | 200 |
| Reports | `POST /inspections/{inspection_id}/report` | SURVEYOR | 200 |
| Video | `POST /inspections/{inspection_id}/video-sessions` | CLAIMS_OFFICER, SURVEYOR | 201 |
| Video | `GET /inspections/{inspection_id}/video-sessions` | CUSTOMER, AGENT, CLAIMS_OFFICER, SURVEYOR, MANAGER | 200 |
| Video | `POST /video-sessions/{session_id}/token` | CUSTOMER, SURVEYOR (participants only; not ADMIN) | 200 |
| Video | `POST /video-sessions/{session_id}/end` | CLAIMS_OFFICER, SURVEYOR | 200 |
| Video | `POST /video-sessions/{session_id}/cancel` | CLAIMS_OFFICER, SURVEYOR | 200 |

A browser `GET /` with an HTML `Accept` header serves the web app (when it is
built into the image) or redirects to `/login`. API clients still get the
JSON health response.

#### Uploading evidence

1. `POST /claims/{claim_id}/evidence/upload-url` with `category` (`PHOTO`,
   `VIDEO` or `DOCUMENT`), `filename`, `content_type`, `size_bytes`
   and, optionally, `angle`, `inspection_id` and `evidence_request_id`. The
   response holds the evidence record and an `upload_url` that is valid for
   10 minutes.
2. `PUT` the file to `upload_url` with its `Content-Type`. This request goes
   to Supabase Storage, not to the API, and needs no bearer token.
3. `POST …/evidence/{evidence_id}/confirm`. The API checks the stored file's
   size, type and first bytes. On a mismatch it deletes the file and returns
   400.

Allowed types: JPEG, PNG, WebP and HEIC photos up to 10 MB; MP4 and MOV videos
up to 50 MB (set by `EVIDENCE_MAX_VIDEO_BYTES`); PDF documents up to 15 MB. A claim can hold at most 60 files.
Uploads are refused (409) on rejected or settled claims, for an inspection
that is no longer open, or for a closed request.
`GET …/evidence/{evidence_id}/url` returns a viewing link valid for
5 minutes.

#### Video tokens

`POST /video-sessions/{session_id}/token` returns `server_url`, `token`,
`room`, `identity`, `expires_in` (900 seconds) and `recording: false`. It is
issued only to the claim's customer and the inspection's assigned surveyor,
from 15 minutes before `scheduled_start` until 2 hours after. Outside that
window it returns 409. The first token marks the session `LIVE` and the
inspection `IN_PROGRESS`.

#### Inspection report

`POST /inspections/{inspection_id}/report` takes `findings_summary`,
`recommendation` (`APPROVE_REPAIR`, `TOTAL_LOSS` or `PHYSICAL_REQUIRED`) and
an optional `vehicle_condition`. At least one finding is required.
Each finding becomes a draft damage assessment (`approved_cost` null). The
inspection becomes `COMPLETED`. With `PHYSICAL_REQUIRED` it becomes
`REFERRED` instead, and a new `PHYSICAL` inspection request is created. A
surveyor's report never changes the claim decision.

Successful DELETE requests return a JSON message and therefore use `200 OK`
rather than `204 No Content`.

## Error status codes

| Status | Meaning |
| ---: | --- |
| 400 | The request is well-formed but violates a business validation rule. |
| 404 | The requested resource or required related resource does not exist. |
| 409 | A unique/database constraint conflicts with the request, or the requested state transition is not allowed. |
| 401 | Authentication is missing, invalid, or expired; login credentials are invalid. |
| 403 | The authenticated role is not allowed to perform the operation. |
| 422 | Request validation failed, including invalid fields or pagination parameters. |
| 503 | Evidence storage or video is not configured on the server (missing Supabase or LiveKit settings). |

List and report endpoints return `200 OK` with an empty collection or zero-valued
summary when there is no matching data. Pagination is supported on claims,
accidents, inspections, damage assessments, and surveyors with `skip` (default
`0`) and `limit` (default `100`, maximum `100`).

Claim status decisions use `PATCH /claims/{claim_id}/status`. A claim must move
from `SUBMITTED` to `UNDER_REVIEW` before it can be set to `APPROVED` or
`REJECTED`; decision states are terminal. `INSPECTION_PENDING`,
`INFO_REQUESTED` and `SETTLED` are set by the system: while an inspection is
open, while an evidence request is open, and when payments cover the
settlement. Approval returns 409 unless the claim has a `COMPLETED`
inspection with a surveyor and at least one approved damage assessment.
Rejection returns 400 without a non-blank `reason`. Both decisions and every
other change are recorded in the claim's timeline. See `architecture.md` for
the full state diagrams. The endpoint is available to
`CLAIMS_OFFICER` and `ADMIN`, and the officer makes the eligibility decision.
Damage-assessment approval is also available only to `CLAIMS_OFFICER` and
`ADMIN`; settlement records are created or updated by `FINANCE` or `ADMIN`
using the documented `POST` and `PUT` operations.