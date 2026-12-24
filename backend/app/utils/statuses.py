"""Status values and allowed transitions shared by services and schemas."""

from typing import Literal

from app.utils.exceptions import InvalidStateTransitionError

# Claims -------------------------------------------------------------------

ClaimStatus = Literal[
    "SUBMITTED",
    "UNDER_REVIEW",
    "INSPECTION_PENDING",
    "INFO_REQUESTED",
    "APPROVED",
    "REJECTED",
    "SETTLED",
]

# Transitions a person may request through PATCH /claims/{id}/status.
# INSPECTION_PENDING, INFO_REQUESTED and SETTLED are set by the system.
CLAIM_MANUAL_TRANSITIONS: dict[str, set[str]] = {
    "SUBMITTED": {"UNDER_REVIEW"},
    "UNDER_REVIEW": {"APPROVED", "REJECTED"},
}

# Once decided, a claim's core fields can no longer be edited.
CLAIM_LOCKED_STATUSES = {"APPROVED", "REJECTED", "SETTLED"}

# Inspections ---------------------------------------------------------------

InspectionStatus = Literal[
    "REQUESTED",
    "SCHEDULED",
    "IN_PROGRESS",
    "SUBMITTED",
    "COMPLETED",
    "REFERRED",
    "CANCELLED",
]

INSPECTION_TRANSITIONS: dict[str, set[str]] = {
    "REQUESTED": {"SCHEDULED", "IN_PROGRESS", "CANCELLED"},
    "SCHEDULED": {"IN_PROGRESS", "SUBMITTED", "COMPLETED", "REFERRED", "CANCELLED"},
    "IN_PROGRESS": {"SUBMITTED", "COMPLETED", "REFERRED", "CANCELLED"},
    "SUBMITTED": {"IN_PROGRESS", "COMPLETED", "REFERRED", "CANCELLED"},
    "COMPLETED": set(),
    "REFERRED": set(),
    "CANCELLED": set(),
}

# Inspections that still occupy a surveyor's capacity.
INSPECTION_ACTIVE_STATUSES = {"REQUESTED", "SCHEDULED", "IN_PROGRESS", "SUBMITTED"}

# Settlements and payments --------------------------------------------------

SettlementStatus = Literal["PENDING", "PROCESSING", "PAID", "CANCELLED"]

# Transitions Finance may request directly; PAID is set by the system when
# successful payments cover the final amount.
SETTLEMENT_MANUAL_TRANSITIONS: dict[str, set[str]] = {
    "PENDING": {"PROCESSING", "CANCELLED"},
    "PROCESSING": {"PENDING", "CANCELLED"},
    "PAID": set(),
    "CANCELLED": {"PENDING"},
}

# Surveyors -----------------------------------------------------------------

SURVEYOR_UNASSIGNABLE_STATUSES = {"UNAVAILABLE", "ON_LEAVE", "INACTIVE"}


def ensure_transition(
    kind: str, current: str, requested: str, transitions: dict[str, set[str]]
) -> None:
    """Raise InvalidStateTransitionError unless current -> requested is allowed."""
    if current == requested:
        return
    if requested not in transitions.get(current, set()):
        raise InvalidStateTransitionError(
            f"Cannot change {kind} status from {current} to {requested}"
        )
