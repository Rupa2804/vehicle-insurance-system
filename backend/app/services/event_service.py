"""Claim audit history and in-app notifications.

Every state change calls :meth:`EventService.record` before the caller commits,
so the audit row, the notifications and the change itself are saved in one
transaction. Nothing here commits.
"""

from collections.abc import Iterable

from sqlalchemy.orm import Session

from app.models.claim import Claim
from app.models.claim_event import ClaimEvent
from app.models.inspection import Inspection
from app.models.notification import Notification
from app.models.user import User

# Audience keys understood by ``record(notify=...)``.
CUSTOMER = "customer"
OFFICERS = "officers"
SURVEYOR = "surveyor"
FINANCE = "finance"

# event_type -> (title, body). Bodies may use {claim_number} and detail keys.
_TEMPLATES: dict[str, tuple[str, str]] = {
    "CLAIM_SUBMITTED": ("Claim submitted", "Claim {claim_number} was submitted."),
    "CLAIM_STATUS_CHANGED": (
        "Claim status updated",
        "Claim {claim_number} is now {to_status}.",
    ),
    "CLAIM_APPROVED": ("Claim approved", "Claim {claim_number} was approved."),
    "CLAIM_REJECTED": (
        "Claim rejected",
        "Claim {claim_number} was rejected. Reason: {reason}",
    ),
    "EVIDENCE_UPLOADED": (
        "Evidence uploaded",
        "New {category} evidence was added to claim {claim_number}.",
    ),
    "EVIDENCE_REQUESTED": (
        "More evidence needed",
        "Please add more evidence to claim {claim_number}: {message}",
    ),
    "EVIDENCE_REQUEST_CLOSED": (
        "Evidence request closed",
        "An evidence request on claim {claim_number} was {outcome}.",
    ),
    "SELF_INSPECTION_STARTED": (
        "Self-inspection started",
        "A self-inspection was started for claim {claim_number}.",
    ),
    "SELF_INSPECTION_SUBMITTED": (
        "Self-inspection submitted",
        "The customer submitted a self-inspection for claim {claim_number}.",
    ),
    "REMOTE_INSPECTION_REQUESTED": (
        "Video inspection requested",
        "A video inspection was requested for claim {claim_number}.",
    ),
    "INSPECTION_ASSIGNED": (
        "Inspection assigned",
        "A {inspection_type} inspection for claim {claim_number} was assigned to you.",
    ),
    "INSPECTION_SCHEDULED": (
        "Inspection scheduled",
        "A {inspection_type} inspection was scheduled for claim {claim_number}.",
    ),
    "INSPECTION_STATUS_CHANGED": (
        "Inspection updated",
        "The inspection for claim {claim_number} is now {to_status}.",
    ),
    "INSPECTION_COMPLETED": (
        "Inspection completed",
        "The inspection for claim {claim_number} is complete.",
    ),
    "INSPECTION_REFERRED": (
        "Physical inspection needed",
        "The video inspection for claim {claim_number} was referred for a physical inspection.",
    ),
    "VIDEO_SESSION_SCHEDULED": (
        "Video inspection scheduled",
        "A video inspection for claim {claim_number} is scheduled for {scheduled_start}.",
    ),
    "VIDEO_SESSION_CANCELLED": (
        "Video inspection cancelled",
        "The video inspection for claim {claim_number} was cancelled.",
    ),
    "VIDEO_SESSION_ENDED": (
        "Video inspection ended",
        "The video inspection for claim {claim_number} has ended.",
    ),
    "ASSESSMENT_CREATED": (
        "Damage assessment added",
        "A damage assessment was added to claim {claim_number}.",
    ),
    "ASSESSMENT_APPROVED": (
        "Assessment approved",
        "A damage assessment on claim {claim_number} was approved.",
    ),
    "SETTLEMENT_INITIATED": (
        "Settlement started",
        "A settlement of {final_amount} was started for claim {claim_number}.",
    ),
    "SETTLEMENT_UPDATED": (
        "Settlement updated",
        "The settlement for claim {claim_number} was updated.",
    ),
    "PAYMENT_COMPLETED": (
        "Payment completed",
        "A payment of {amount} for claim {claim_number} was completed.",
    ),
    "PAYMENT_FAILED": (
        "Payment failed",
        "A payment of {amount} for claim {claim_number} failed.",
    ),
    "PAYMENT_REFUNDED": (
        "Payment refunded",
        "A payment of {amount} for claim {claim_number} was refunded.",
    ),
}


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:
        return ""


class EventService:

    def __init__(self, db: Session):
        self.db = db

    # Recipients -----------------------------------------------------------

    def _users_with_role(self, role: str) -> list[int]:
        rows = (
            self.db.query(User.id)
            .filter(User.role == role, User.is_active.is_(True))
            .all()
        )
        return [row[0] for row in rows]

    def _customer_users(self, claim: Claim) -> list[int]:
        rows = (
            self.db.query(User.id)
            .filter(User.customer_id == claim.customer_id, User.is_active.is_(True))
            .all()
        )
        return [row[0] for row in rows]

    def _surveyor_users(self, surveyor_ids: Iterable[int]) -> list[int]:
        ids = [sid for sid in surveyor_ids if sid is not None]
        if not ids:
            return []
        rows = (
            self.db.query(User.id)
            .filter(User.surveyor_id.in_(ids), User.is_active.is_(True))
            .all()
        )
        return [row[0] for row in rows]

    def _recipients(
        self, claim: Claim, audiences: Iterable[str], surveyor_id: int | None
    ) -> set[int]:
        recipients: set[int] = set()
        for audience in audiences:
            if audience == CUSTOMER:
                recipients.update(self._customer_users(claim))
            elif audience == OFFICERS:
                recipients.update(self._users_with_role("CLAIMS_OFFICER"))
            elif audience == FINANCE:
                recipients.update(self._users_with_role("FINANCE"))
            elif audience == SURVEYOR:
                if surveyor_id is None:
                    surveyor_ids = [
                        row[0]
                        for row in self.db.query(Inspection.surveyor_id)
                        .filter(Inspection.claim_id == claim.id)
                        .distinct()
                        .all()
                    ]
                else:
                    surveyor_ids = [surveyor_id]
                recipients.update(self._surveyor_users(surveyor_ids))
        return recipients

    # Recording ------------------------------------------------------------

    def record(
        self,
        claim: Claim | int,
        event_type: str,
        actor: User | None = None,
        *,
        from_status: str | None = None,
        to_status: str | None = None,
        details: dict | None = None,
        internal: bool = False,
        notify: Iterable[str] = (),
        surveyor_id: int | None = None,
    ) -> ClaimEvent:
        """Write one audit event and notify the given audiences (not the actor)."""
        if isinstance(claim, int):
            claim = self.db.get(Claim, claim)
        details = {key: _jsonable(value) for key, value in (details or {}).items()}
        event = ClaimEvent(
            claim_id=claim.id,
            actor_user_id=actor.id if actor is not None else None,
            event_type=event_type,
            from_status=from_status,
            to_status=to_status,
            details=details,
            internal=internal,
        )
        self.db.add(event)

        notify = list(notify)
        if notify:
            title, body = _TEMPLATES.get(
                event_type, ("Claim update", "Claim {claim_number} was updated.")
            )
            values = _SafeDict(
                claim_number=claim.claim_number,
                to_status=to_status or "",
                **{key: str(value) for key, value in details.items()},
            )
            text = body.format_map(values).strip()
            for user_id in self._recipients(claim, notify, surveyor_id):
                if actor is not None and user_id == actor.id:
                    continue
                self.db.add(
                    Notification(
                        user_id=user_id,
                        claim_id=claim.id,
                        event_type=event_type,
                        title=title,
                        body=text,
                    )
                )
        self.db.flush()
        return event


def _jsonable(value):
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return str(value)
