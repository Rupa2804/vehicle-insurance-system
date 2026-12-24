"""Live video inspections through LiveKit.

The browser never sees the LiveKit API secret. The backend signs a short-lived
access token that lets one person join one room, and only the claim's
customer and the assigned surveyor can get one. Calls are not recorded:
no token grants recording, and no recording is started.
"""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException, status
from jose import jwt
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.models.claim import Claim
from app.models.inspection import Inspection
from app.models.user import User
from app.models.video_session import VideoSession
from app.services.event_service import CUSTOMER, SURVEYOR, EventService
from app.utils.exceptions import ConflictError, NotFoundError, ValidationError

_OPEN_SESSION_STATUSES = {"SCHEDULED", "LIVE"}


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def livekit_configured() -> bool:
    return bool(settings.LIVEKIT_URL and settings.LIVEKIT_API_KEY and settings.LIVEKIT_API_SECRET)


def create_livekit_token(
    identity: str, name: str, room: str, *, room_admin: bool = False
) -> str:
    """Sign a LiveKit access token for one participant in one room."""
    now = datetime.now(timezone.utc)
    claims = {
        "iss": settings.LIVEKIT_API_KEY,
        "sub": identity,
        "name": name,
        "nbf": int(now.timestamp()) - 10,
        "exp": int((now + timedelta(seconds=settings.VIDEO_TOKEN_TTL_SECONDS)).timestamp()),
        "video": {
            "room": room,
            "roomJoin": True,
            "canPublish": True,
            "canSubscribe": True,
            "canPublishData": True,
            "roomAdmin": room_admin,
            "roomRecord": False,
        },
    }
    return jwt.encode(claims, settings.LIVEKIT_API_SECRET, algorithm="HS256")


class VideoService:

    def __init__(self, db: Session):
        self.db = db
        self.events = EventService(db)

    def _inspection(self, inspection_id: int) -> Inspection:
        inspection = self.db.get(Inspection, inspection_id)
        if inspection is None:
            raise NotFoundError("Inspection not found")
        return inspection

    def get_session(self, session_id: int) -> VideoSession:
        session = self.db.get(VideoSession, session_id)
        if session is None:
            raise NotFoundError("Video session not found")
        return session

    def list_sessions(self, inspection_id: int) -> list[VideoSession]:
        self._inspection(inspection_id)
        return (
            self.db.query(VideoSession)
            .filter(VideoSession.inspection_id == inspection_id)
            .order_by(VideoSession.scheduled_start.desc(), VideoSession.id.desc())
            .all()
        )

    def create_session(self, inspection_id: int, data, actor: User) -> VideoSession:
        inspection = self._inspection(inspection_id)
        if inspection.inspection_type != "REMOTE":
            raise ConflictError("Video sessions are only for video inspections")
        if inspection.surveyor_id is None:
            raise ConflictError("Assign a surveyor before scheduling the call")
        if inspection.status not in {"SCHEDULED", "IN_PROGRESS"}:
            raise ConflictError(f"The inspection is {inspection.status.lower()}")
        open_session = (
            self.db.query(VideoSession.id)
            .filter(
                VideoSession.inspection_id == inspection_id,
                VideoSession.status.in_(_OPEN_SESSION_STATUSES),
            )
            .first()
        )
        if open_session is not None:
            raise ConflictError("This inspection already has an open video session")

        start = data.scheduled_start or inspection.scheduled_start
        if start is None:
            raise ValidationError("Give a start time for the call")
        start = _aware(start)
        if start < datetime.now(timezone.utc) - timedelta(minutes=5):
            raise ValidationError("The scheduled time cannot be in the past")

        session = VideoSession(
            inspection_id=inspection_id,
            room_name=f"insp-{inspection_id}-{uuid4().hex[:12]}",
            scheduled_start=start,
            status="SCHEDULED",
            recording_enabled=False,
            created_by_user_id=actor.id,
        )
        self.db.add(session)
        inspection.scheduled_start = start
        self.db.flush()
        self.events.record(
            inspection.claim_id,
            "VIDEO_SESSION_SCHEDULED",
            actor,
            details={"session_id": session.id, "scheduled_start": start},
            notify=[CUSTOMER, SURVEYOR],
            surveyor_id=inspection.surveyor_id,
        )
        self.db.commit()
        self.db.refresh(session)
        return session

    def issue_token(self, session_id: int, user: User) -> dict:
        session = self.get_session(session_id)
        inspection = self._inspection(session.inspection_id)
        claim = self.db.get(Claim, inspection.claim_id)

        # Only the two people on the call may join; scope checks have already
        # ensured the customer owns the claim and the surveyor is assigned.
        if user.role == "CUSTOMER":
            participant = user.customer_id is not None and claim.customer_id == user.customer_id
            room_admin = False
        elif user.role == "SURVEYOR":
            participant = (
                user.surveyor_id is not None and inspection.surveyor_id == user.surveyor_id
            )
            room_admin = True
        else:
            participant = False
            room_admin = False
        if not participant:
            raise NotFoundError("Video session not found")

        if session.status not in _OPEN_SESSION_STATUSES:
            raise ConflictError(f"This call has {session.status.lower()}")
        now = datetime.now(timezone.utc)
        start = _aware(session.scheduled_start)
        opens = start - timedelta(minutes=settings.VIDEO_JOIN_EARLY_MINUTES)
        closes = start + timedelta(minutes=settings.VIDEO_JOIN_LATE_MINUTES)
        if now < opens:
            raise ConflictError(
                f"The call opens {settings.VIDEO_JOIN_EARLY_MINUTES} minutes before its start time"
            )
        if now > closes:
            raise ConflictError("The time for this call has passed; please reschedule")
        if not livekit_configured():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Video calls are not configured",
            )

        identity = f"user-{user.id}"
        name = "Surveyor" if user.role == "SURVEYOR" else "Customer"
        token = create_livekit_token(identity, name, session.room_name, room_admin=room_admin)

        if session.status == "SCHEDULED":
            session.status = "LIVE"
            session.started_at = now
        if inspection.status == "SCHEDULED":
            inspection.status = "IN_PROGRESS"
        self.db.commit()
        return {
            "server_url": settings.LIVEKIT_URL,
            "token": token,
            "room_name": session.room_name,
            "identity": identity,
            "expires_in": settings.VIDEO_TOKEN_TTL_SECONDS,
            "recording": False,
        }

    def _close(self, session_id: int, actor: User, outcome: str) -> VideoSession:
        session = self.get_session(session_id)
        inspection = self._inspection(session.inspection_id)
        if outcome == "CANCELLED" and session.status != "SCHEDULED":
            raise ConflictError("Only a call that has not started can be cancelled")
        if outcome == "ENDED" and session.status not in _OPEN_SESSION_STATUSES:
            raise ConflictError(f"This call has already {session.status.lower()}")
        session.status = outcome
        session.ended_at = datetime.now(timezone.utc)
        self.events.record(
            inspection.claim_id,
            "VIDEO_SESSION_ENDED" if outcome == "ENDED" else "VIDEO_SESSION_CANCELLED",
            actor,
            details={"session_id": session.id},
            notify=[CUSTOMER],
        )
        self.db.commit()
        self.db.refresh(session)
        return session

    def end_session(self, session_id: int, actor: User) -> VideoSession:
        return self._close(session_id, actor, "ENDED")

    def cancel_session(self, session_id: int, actor: User) -> VideoSession:
        return self._close(session_id, actor, "CANCELLED")
