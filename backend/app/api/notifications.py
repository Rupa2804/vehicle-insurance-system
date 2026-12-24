from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.permissions import authorize_request
from app.database.database import get_db
from app.models.claim import Claim
from app.models.claim_event import ClaimEvent
from app.models.notification import Notification
from app.models.user import User
from app.schemas.notification import (
    ClaimEventResponse,
    NotificationResponse,
    UnreadCount,
)

router = APIRouter(
    tags=["Notifications and timeline"],
    dependencies=[Depends(authorize_request)],
)


@router.get("/notifications/", response_model=list[NotificationResponse])
def list_notifications(
    unread_only: bool = False,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
):
    query = db.query(Notification).filter(Notification.user_id == user.id)
    if unread_only:
        query = query.filter(Notification.read_at.is_(None))
    return (
        query.order_by(Notification.created_at.desc(), Notification.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/notifications/unread-count", response_model=UnreadCount)
def unread_count(
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
):
    count = (
        db.query(Notification)
        .filter(Notification.user_id == user.id, Notification.read_at.is_(None))
        .count()
    )
    return UnreadCount(unread=count)


@router.post(
    "/notifications/{notification_id}/read", response_model=NotificationResponse
)
def mark_read(
    notification_id: int,
    db: Session = Depends(get_db),
):
    # Ownership is checked by authorize_request (record scope).
    notification = db.get(Notification, notification_id)
    if notification.read_at is None:
        notification.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(notification)
    return notification


@router.post("/notifications/read-all", response_model=UnreadCount)
def mark_all_read(
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
):
    db.query(Notification).filter(
        Notification.user_id == user.id, Notification.read_at.is_(None)
    ).update({Notification.read_at: datetime.now(timezone.utc)})
    db.commit()
    return UnreadCount(unread=0)


@router.get("/claims/{claim_id}/timeline", response_model=list[ClaimEventResponse])
def claim_timeline(
    claim_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
):
    claim = db.get(Claim, claim_id)
    if claim is None or (
        user.role == "FINANCE" and claim.status not in {"APPROVED", "SETTLED"}
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim not found")

    query = (
        db.query(ClaimEvent, User.role)
        .outerjoin(User, User.id == ClaimEvent.actor_user_id)
        .filter(ClaimEvent.claim_id == claim_id)
    )
    if user.role == "CUSTOMER":
        query = query.filter(ClaimEvent.internal.is_(False))
    rows = query.order_by(ClaimEvent.created_at.desc(), ClaimEvent.id.desc()).all()
    return [
        ClaimEventResponse(
            id=event.id,
            claim_id=event.claim_id,
            event_type=event.event_type,
            from_status=event.from_status,
            to_status=event.to_status,
            details=event.details or {},
            actor_role=role,
            internal=event.internal,
            created_at=event.created_at,
        )
        for event, role in rows
    ]
