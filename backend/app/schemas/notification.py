from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NotificationResponse(BaseModel):
    id: int
    claim_id: int | None
    event_type: str
    title: str
    body: str
    read_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UnreadCount(BaseModel):
    unread: int


class ClaimEventResponse(BaseModel):
    id: int
    claim_id: int
    event_type: str
    from_status: str | None
    to_status: str | None
    details: dict
    actor_role: str | None
    internal: bool
    created_at: datetime
