from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Integer,
    String,
    Text,
    Numeric,
    DateTime,
    ForeignKey,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Inspection(Base):
    __tablename__ = "inspections"
    __table_args__ = (
        # SELF inspections and unassigned remote requests have no surveyor yet;
        # every other inspection must name one.
        CheckConstraint(
            "surveyor_id IS NOT NULL OR inspection_type = 'SELF' "
            "OR status IN ('REQUESTED', 'CANCELLED')",
            name="ck_inspections_surveyor_required",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, index=True
    )

    claim_id: Mapped[int] = mapped_column(
        ForeignKey("claims.id"), nullable=False, index=True
    )

    surveyor_id: Mapped[int | None] = mapped_column(
        ForeignKey("surveyors.id"), nullable=True, index=True
    )

    # SELF (customer photos), REMOTE (video call) or PHYSICAL (on site).
    inspection_type: Mapped[str] = mapped_column(
        String(20), default="PHYSICAL", server_default=text("'PHYSICAL'"),
        nullable=False, index=True,
    )

    inspection_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    scheduled_start: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    vehicle_condition: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    damage_summary: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    findings_summary: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    # APPROVE_REPAIR, TOTAL_LOSS, PHYSICAL_REQUIRED or MORE_EVIDENCE.
    recommendation: Mapped[str | None] = mapped_column(
        String(30), nullable=True
    )

    estimated_cost: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )

    remarks: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    status: Mapped[str] = mapped_column(
        String(30), default="SCHEDULED", nullable=False
    )
