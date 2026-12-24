from datetime import datetime

from pydantic import BaseModel, ConfigDict


class VideoSessionCreate(BaseModel):
    scheduled_start: datetime | None = None


class VideoSessionResponse(BaseModel):
    id: int
    inspection_id: int
    room_name: str
    scheduled_start: datetime
    started_at: datetime | None
    ended_at: datetime | None
    status: str
    recording_enabled: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class VideoToken(BaseModel):
    server_url: str
    token: str
    room_name: str
    identity: str
    expires_in: int
    recording: bool
