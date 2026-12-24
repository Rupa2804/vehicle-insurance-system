from datetime import datetime, timezone

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class ClaimEvidence(Base):
    """Metadata for one photo, video or document stored in Supabase Storage."""

    __tablename__ = "claim_evidence"
    __table_args__ = (Index("ix_claim_evidence_claim_created", "claim_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id"), nullable=False, index=True)
    inspection_id: Mapped[int | None] = mapped_column(
        ForeignKey("inspections.id"), nullable=True, index=True
    )
    evidence_request_id: Mapped[int | None] = mapped_column(
        ForeignKey("evidence_requests.id"), nullable=True, index=True
    )
    uploaded_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    # PHOTO, VIDEO or DOCUMENT.
    category: Mapped[str] = mapped_column(String(20), nullable=False)
    # FRONT, REAR, LEFT, RIGHT, CLOSE_UP, INTERIOR, ODOMETER or OTHER.
    angle: Mapped[str | None] = mapped_column(String(20), nullable=True)
    storage_path: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), nullable=False
    )
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # PENDING_UPLOAD, UPLOADED, REJECTED or DELETED.
    status: Mapped[str] = mapped_column(String(20), default="PENDING_UPLOAD", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
