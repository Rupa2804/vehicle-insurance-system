from datetime import date, datetime, timezone

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class EvidenceRequest(Base):
    """A request from a surveyor or claims officer for more evidence."""

    __tablename__ = "evidence_requests"
    __table_args__ = (Index("ix_evidence_requests_claim_status", "claim_id", "status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id"), nullable=False, index=True)
    inspection_id: Mapped[int | None] = mapped_column(
        ForeignKey("inspections.id"), nullable=True
    )
    requested_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    required_angles: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # OPEN, FULFILLED or CANCELLED.
    status: Mapped[str] = mapped_column(String(20), default="OPEN", nullable=False)
    # Claim status to restore once every open request is closed.
    previous_claim_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    fulfilled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
