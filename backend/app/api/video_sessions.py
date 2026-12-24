from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.permissions import authorize_request
from app.database.database import get_db
from app.models.user import User
from app.schemas.video_session import VideoSessionCreate, VideoSessionResponse, VideoToken
from app.services.video_service import VideoService

router = APIRouter(
    tags=["Video inspections"],
    dependencies=[Depends(authorize_request)],
)


@router.post(
    "/inspections/{inspection_id}/video-sessions",
    response_model=VideoSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_video_session(
    inspection_id: int,
    data: VideoSessionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
):
    return VideoService(db).create_session(inspection_id, data, user)


@router.get(
    "/inspections/{inspection_id}/video-sessions",
    response_model=list[VideoSessionResponse],
)
def list_video_sessions(inspection_id: int, db: Session = Depends(get_db)):
    return VideoService(db).list_sessions(inspection_id)


@router.post(
    "/video-sessions/{session_id}/token",
    response_model=VideoToken,
    description=(
        "Short-lived token to join the call. Only the claim's customer and the "
        "assigned surveyor can get one, from 15 minutes before the start time "
        "until 2 hours after. Calls are not recorded."
    ),
)
def video_token(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
):
    return VideoService(db).issue_token(session_id, user)


@router.post("/video-sessions/{session_id}/end", response_model=VideoSessionResponse)
def end_video_session(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
):
    return VideoService(db).end_session(session_id, user)


@router.post("/video-sessions/{session_id}/cancel", response_model=VideoSessionResponse)
def cancel_video_session(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
):
    return VideoService(db).cancel_session(session_id, user)
