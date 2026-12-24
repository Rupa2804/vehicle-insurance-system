# Architecture

GitHub renders the diagrams below. `ER-diagram.png` in this folder shows the
original schema only; the current data model is in
[database-contract.md](database-contract.md).

## System

```mermaid
flowchart LR
    subgraph Browser
        Web["React web app<br/>(Vercel)"]
    end
    subgraph Render
        API["FastAPI API<br/>auth · permissions · services"]
    end
    subgraph Supabase
        DB[("PostgreSQL")]
        Store[("Storage<br/>private bucket claim-evidence")]
    end
    LK["LiveKit Cloud<br/>(video rooms)"]

    Web -- "HTTPS + bearer token" --> API
    API -- "SQLAlchemy" --> DB
    API -- "service-role key<br/>(sign links, check, delete)" --> Store
    Web -- "PUT / GET with a<br/>short-lived signed link" --> Store
    API -. "signs room tokens with<br/>the API secret (no network call)" .-> LK
    Web -- "WebRTC with a<br/>15-minute token" --> LK
```

Secrets stay on the left of the API. The browser gets signed links and
per-room tokens, never keys.

Inside the API, requests flow `api/` (routes) → `services/` (rules and
transactions) → `repositories/` / models. Every route depends on
`authorize_request` in `app/auth/permissions.py`. It checks the role against
an allowlist, then checks that every ID in the URL belongs to the caller
(customers: their own claims; surveyors: claims they are assigned to). A
record outside that scope answers 404, so its existence isn't revealed.

## Evidence upload

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API
    participant S as Supabase Storage
    B->>A: POST /claims/{id}/evidence/upload-url<br/>(type, size, angle)
    A->>A: check role, claim scope, type, size, file count
    A->>S: create signed upload link for claims/{id}/{random}.jpg
    A-->>B: evidence record (PENDING_UPLOAD) + link valid 10 min
    B->>S: PUT file directly (no app token)
    B->>A: POST /claims/{id}/evidence/{eid}/confirm
    A->>S: read size, type and first bytes
    alt file matches what was declared
        A->>A: mark UPLOADED, log event, notify surveyor or officers
        A-->>B: 200
    else mismatch
        A->>S: delete file
        A-->>B: 400 with the reason
    end
```

Viewing works the same way in reverse: `GET …/evidence/{eid}/url` returns a
link valid for 5 minutes.

## Video inspection

```mermaid
sequenceDiagram
    participant O as Claims officer
    participant A as API
    participant S as Surveyor
    participant C as Customer
    participant L as LiveKit
    O->>A: request video inspection (surveyor, start time)
    A-->>C: notification
    A-->>S: notification
    S->>A: schedule session (room insp-{id}-{random})
    Note over C,S: from 15 min before the start time until 2 h after
    C->>A: POST /video-sessions/{id}/token
    A-->>C: token for this room only, 15 min, no recording
    S->>A: POST /video-sessions/{id}/token
    A-->>S: token (room admin)
    C->>L: join
    S->>L: join
    S->>A: end session, add findings, submit report
    A->>A: draft assessments, inspection COMPLETED
```

## Claim lifecycle

```mermaid
stateDiagram-v2
    [*] --> SUBMITTED: customer or agent files
    SUBMITTED --> UNDER_REVIEW: officer starts review
    SUBMITTED --> INSPECTION_PENDING: an inspection opens
    UNDER_REVIEW --> INSPECTION_PENDING: an inspection opens
    INSPECTION_PENDING --> UNDER_REVIEW: no open inspections left
    SUBMITTED --> INFO_REQUESTED: evidence requested
    UNDER_REVIEW --> INFO_REQUESTED: evidence requested
    INSPECTION_PENDING --> INFO_REQUESTED: evidence requested
    INFO_REQUESTED --> UNDER_REVIEW: last request closed
    UNDER_REVIEW --> APPROVED: officer, only if a surveyor completed an<br/>inspection and an assessment is approved
    UNDER_REVIEW --> REJECTED: officer, reason required
    APPROVED --> SETTLED: payments cover the settlement
    SETTLED --> APPROVED: a payment is refunded
    REJECTED --> [*]
    SETTLED --> [*]
```

When the last evidence request closes, the claim goes back to the status it
had before the first request (adjusted if inspections opened or closed in the
meantime). Only `SUBMITTED → UNDER_REVIEW`, `→ APPROVED` and `→ REJECTED` are
set by hand; the rest follow from inspections, requests and payments.

## Inspection lifecycle

```mermaid
stateDiagram-v2
    [*] --> REQUESTED: video or physical request without a surveyor
    [*] --> IN_PROGRESS: customer starts a self-inspection
    [*] --> SCHEDULED: created with a surveyor
    REQUESTED --> SCHEDULED: officer assigns a surveyor
    SCHEDULED --> IN_PROGRESS: call joined or first finding
    IN_PROGRESS --> SUBMITTED: customer submits all six photos
    SUBMITTED --> SUBMITTED: officer assigns a reviewing surveyor
    SCHEDULED --> COMPLETED: surveyor report
    IN_PROGRESS --> COMPLETED: surveyor report
    SUBMITTED --> COMPLETED: surveyor report
    IN_PROGRESS --> REFERRED: report says physical inspection needed<br/>(a new PHYSICAL request is created)
    SCHEDULED --> REFERRED
    SUBMITTED --> REFERRED
    REQUESTED --> CANCELLED
    SCHEDULED --> CANCELLED
    IN_PROGRESS --> CANCELLED
    SUBMITTED --> CANCELLED
    COMPLETED --> [*]
    REFERRED --> [*]
    CANCELLED --> [*]
```

A surveyor holds one capacity slot for each open inspection (default limit 5).
The slot is released when the inspection completes, is referred or is
cancelled. Surveyors who are unavailable, on leave or inactive can't be
assigned.
