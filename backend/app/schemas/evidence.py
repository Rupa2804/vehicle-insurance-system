from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

EvidenceCategory = Literal["PHOTO", "VIDEO", "DOCUMENT"]
EvidenceAngle = Literal[
    "FRONT", "REAR", "LEFT", "RIGHT", "CLOSE_UP", "INTERIOR", "ODOMETER", "OTHER"
]


class EvidenceUploadRequest(BaseModel):
    category: EvidenceCategory
    angle: EvidenceAngle | None = None
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=3, max_length=100)
    size_bytes: int = Field(gt=0)
    inspection_id: int | None = Field(default=None, gt=0)
    evidence_request_id: int | None = Field(default=None, gt=0)


class EvidenceResponse(BaseModel):
    id: int
    claim_id: int
    inspection_id: int | None
    evidence_request_id: int | None
    uploaded_by_user_id: int
    category: str
    angle: str | None
    original_filename: str
    content_type: str
    size_bytes: int
    status: str
    created_at: datetime
    uploaded_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class EvidenceUploadTicket(BaseModel):
    """Where and how the browser uploads the file."""

    evidence: EvidenceResponse
    upload_url: str
    method: Literal["PUT"] = "PUT"
    expires_in: int


class SignedUrl(BaseModel):
    url: str
    expires_in: int


class EvidenceRequestCreate(BaseModel):
    message: str = Field(min_length=3, max_length=2000)
    required_angles: list[EvidenceAngle] = Field(default_factory=list, max_length=8)
    due_date: date | None = None
    inspection_id: int | None = Field(default=None, gt=0)


class EvidenceRequestResponse(BaseModel):
    id: int
    claim_id: int
    inspection_id: int | None
    requested_by_user_id: int
    message: str
    required_angles: list[str]
    due_date: date | None
    status: str
    created_at: datetime
    fulfilled_at: datetime | None

    model_config = ConfigDict(from_attributes=True)
