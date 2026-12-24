from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models.claim import Claim
from app.models.claim_evidence import ClaimEvidence
from app.models.evidence_request import EvidenceRequest
from app.models.inspection import Inspection
from app.models.surveyor import Surveyor
from app.models.user import User
from app.repositories.inspection_repository import InspectionRepository
from app.repositories.claim_repository import ClaimRepository
from app.repositories.surveyor_repository import SurveyorRepository
from app.schemas.inspection import InspectionCreate, InspectionUpdate
from app.services.event_service import CUSTOMER, OFFICERS, SURVEYOR, EventService
from app.utils.exceptions import ConflictError, NotFoundError, ValidationError
from app.utils.statuses import (
    INSPECTION_ACTIVE_STATUSES,
    INSPECTION_TRANSITIONS,
    SURVEYOR_UNASSIGNABLE_STATUSES,
    ensure_transition,
)

# Photos a customer must take before a self-inspection can be submitted.
SELF_INSPECTION_ANGLES = ("FRONT", "REAR", "LEFT", "RIGHT", "ODOMETER", "CLOSE_UP")

# Claims in these statuses can still receive inspections.
_OPEN_CLAIM_STATUSES = {"SUBMITTED", "UNDER_REVIEW", "INSPECTION_PENDING", "INFO_REQUESTED"}


class InspectionService:

    def __init__(self, db: Session):
        self.db = db
        self.repository = InspectionRepository(db)
        self.claim_repository = ClaimRepository(db)
        self.surveyor_repository = SurveyorRepository(db)

    # Surveyor capacity ---------------------------------------------------

    @staticmethod
    def ensure_assignable(surveyor: Surveyor) -> None:
        if surveyor.availability_status in SURVEYOR_UNASSIGNABLE_STATUSES:
            raise ConflictError("Surveyor is not available")
        if surveyor.active_claim_count >= surveyor.max_active_inspections:
            raise ConflictError("Surveyor has no free inspection capacity")

    @staticmethod
    def occupy(surveyor: Surveyor) -> None:
        surveyor.active_claim_count += 1
        if surveyor.availability_status not in SURVEYOR_UNASSIGNABLE_STATUSES:
            surveyor.availability_status = "BUSY"

    @staticmethod
    def release(surveyor: Surveyor | None) -> None:
        if surveyor is None:
            return
        surveyor.active_claim_count = max(0, surveyor.active_claim_count - 1)
        if (
            surveyor.active_claim_count == 0
            and surveyor.availability_status == "BUSY"
        ):
            surveyor.availability_status = "AVAILABLE"

    # Inspections ---------------------------------------------------------

    def create_inspection(self, data: InspectionCreate, actor: User | None = None):
        inspection_data = data.model_dump()

        claim = self.claim_repository.get_by_id(
            inspection_data["claim_id"]
        )
        if not claim:
            raise NotFoundError("Claim not found")

        surveyor = self.surveyor_repository.get_by_id(
            inspection_data["surveyor_id"]
        )
        if not surveyor:
            raise NotFoundError("Surveyor not found")

        self.ensure_assignable(surveyor)

        inspection = self.repository.create(inspection_data)
        self.occupy(surveyor)
        EventService(self.db).record(
            claim,
            "INSPECTION_SCHEDULED",
            actor,
            details={
                "inspection_id": inspection.id,
                "inspection_type": inspection.inspection_type,
                "inspection_date": inspection.inspection_date,
            },
            notify=[CUSTOMER, SURVEYOR],
            surveyor_id=surveyor.id,
        )
        self.sync_claim_status(claim.id, actor)

        self.db.commit()
        self.db.refresh(inspection)

        return inspection

    def get_inspection(self, inspection_id: int):
        inspection = self.repository.get_by_id(inspection_id)

        if not inspection:
            raise NotFoundError("Inspection not found")

        return inspection

    def get_inspections_for_claim(self, claim_id: int):
        claim = self.claim_repository.get_by_id(claim_id)
        if not claim:
            raise NotFoundError("Claim not found")

        return self.repository.get_by_claim_id(claim_id)

    def get_all_inspections(self, skip: int = 0, limit: int = 100):
        if skip < 0 or limit < 1 or limit > 100:
            raise ValueError(
                "skip must be non-negative and limit must be between 1 and 100"
            )

        return self.repository.get_all(skip=skip, limit=limit)

    def update_inspection(
        self, inspection_id: int, data: InspectionUpdate, actor: User | None = None
    ):
        inspection = self.repository.get_by_id(inspection_id)

        if not inspection:
            raise NotFoundError("Inspection not found")

        update_data = data.model_dump(exclude_unset=True)
        was_active = inspection.status in INSPECTION_ACTIVE_STATUSES

        if "status" in update_data and update_data["status"] is not None:
            ensure_transition(
                "inspection",
                inspection.status,
                update_data["status"],
                INSPECTION_TRANSITIONS,
            )
        elif "status" in update_data:
            update_data.pop("status")

        if (
            update_data.get("status") == "COMPLETED"
            and inspection.inspection_type == "SELF"
            and update_data.get("surveyor_id", inspection.surveyor_id) is None
        ):
            raise ConflictError(
                "A self-inspection must be reviewed by a surveyor before it is completed"
            )

        if "surveyor_id" in update_data:
            if not was_active:
                raise ConflictError(
                    "A finished inspection cannot be reassigned"
                )
            surveyor = self.surveyor_repository.get_by_id(
                update_data["surveyor_id"]
            )
            if not surveyor:
                raise NotFoundError("Surveyor not found")

            if surveyor.id != inspection.surveyor_id:
                self.ensure_assignable(surveyor)
                if inspection.surveyor_id is not None:
                    self.release(
                        self.surveyor_repository.get_by_id(inspection.surveyor_id)
                    )
                self.occupy(surveyor)

        new_status = update_data.get("status", inspection.status)
        now_active = new_status in INSPECTION_ACTIVE_STATUSES
        if was_active and not now_active:
            # Free the surveyor's slot once the inspection is finished.
            surveyor_id = update_data.get("surveyor_id", inspection.surveyor_id)
            if surveyor_id is not None:
                self.release(self.surveyor_repository.get_by_id(surveyor_id))
            if new_status == "COMPLETED" and inspection.completed_at is None:
                update_data["completed_at"] = datetime.now(timezone.utc)

        previous_status = inspection.status
        previous_surveyor = inspection.surveyor_id
        inspection = self.repository.update(inspection, update_data)
        self.record_changes(inspection, previous_status, previous_surveyor, actor)
        self.sync_claim_status(inspection.claim_id, actor)
        self.db.commit()
        self.db.refresh(inspection)

        return inspection

    def record_changes(
        self,
        inspection,
        previous_status: str,
        previous_surveyor: int | None,
        actor: User | None,
    ) -> None:
        events = EventService(self.db)
        details = {
            "inspection_id": inspection.id,
            "inspection_type": inspection.inspection_type,
        }
        if inspection.surveyor_id != previous_surveyor and inspection.surveyor_id is not None:
            events.record(
                inspection.claim_id,
                "INSPECTION_ASSIGNED",
                actor,
                details=details,
                notify=[SURVEYOR],
                surveyor_id=inspection.surveyor_id,
            )
        if inspection.status != previous_status:
            event_type, notify = {
                "COMPLETED": ("INSPECTION_COMPLETED", [CUSTOMER, OFFICERS]),
                "REFERRED": ("INSPECTION_REFERRED", [CUSTOMER, OFFICERS]),
            }.get(inspection.status, ("INSPECTION_STATUS_CHANGED", [CUSTOMER]))
            events.record(
                inspection.claim_id,
                event_type,
                actor,
                from_status=previous_status,
                to_status=inspection.status,
                details=details,
                notify=notify,
            )

    def delete_inspection(self, inspection_id: int):
        inspection = self.repository.get_by_id(inspection_id)

        if not inspection:
            raise NotFoundError("Inspection not found")

        if (
            inspection.status in INSPECTION_ACTIVE_STATUSES
            and inspection.surveyor_id is not None
        ):
            self.release(
                self.surveyor_repository.get_by_id(inspection.surveyor_id)
            )

        claim_id = inspection.claim_id
        self.repository.delete(inspection)
        self.db.flush()
        self.sync_claim_status(claim_id, None)
        self.db.commit()

        return {"message": "Inspection deleted successfully"}

    # Claim status follows its inspections ---------------------------------

    def sync_claim_status(self, claim_id: int, actor: User | None) -> None:
        """Keep the claim in INSPECTION_PENDING while any inspection is open.

        SUBMITTED or UNDER_REVIEW claims move to INSPECTION_PENDING when an
        inspection opens, and back to UNDER_REVIEW once none is open. While
        the claim waits for evidence (INFO_REQUESTED) only the status it will
        return to is adjusted.
        """
        self.db.flush()
        claim = self.db.get(Claim, claim_id)
        if claim is None:
            return
        active = (
            self.db.query(Inspection.id)
            .filter(
                Inspection.claim_id == claim_id,
                Inspection.status.in_(INSPECTION_ACTIVE_STATUSES),
            )
            .first()
            is not None
        )

        def target(current: str) -> str:
            if active and current in {"SUBMITTED", "UNDER_REVIEW"}:
                return "INSPECTION_PENDING"
            if not active and current == "INSPECTION_PENDING":
                return "UNDER_REVIEW"
            return current

        if claim.status == "INFO_REQUESTED":
            for request in (
                self.db.query(EvidenceRequest)
                .filter(
                    EvidenceRequest.claim_id == claim_id,
                    EvidenceRequest.status == "OPEN",
                    EvidenceRequest.previous_claim_status.isnot(None),
                )
                .all()
            ):
                request.previous_claim_status = target(request.previous_claim_status)
            return

        new_status = target(claim.status)
        if new_status != claim.status:
            previous = claim.status
            claim.status = new_status
            EventService(self.db).record(
                claim,
                "CLAIM_STATUS_CHANGED",
                actor,
                from_status=previous,
                to_status=new_status,
            )

    # Self-inspection -------------------------------------------------------

    def _open_claim(self, claim_id: int) -> Claim:
        claim = self.db.get(Claim, claim_id)
        if claim is None:
            raise NotFoundError("Claim not found")
        if claim.status not in _OPEN_CLAIM_STATUSES:
            raise ConflictError(
                f"Inspections cannot be started for a claim in status {claim.status}"
            )
        return claim

    def _active_of_type(self, claim_id: int, inspection_type: str) -> Inspection | None:
        return (
            self.db.query(Inspection)
            .filter(
                Inspection.claim_id == claim_id,
                Inspection.inspection_type == inspection_type,
                Inspection.status.in_(INSPECTION_ACTIVE_STATUSES),
            )
            .first()
        )

    def start_self_inspection(self, claim_id: int, actor: User) -> tuple[Inspection, bool]:
        """Start (or return the already open) self-inspection for a claim."""
        claim = self._open_claim(claim_id)
        existing = self._active_of_type(claim_id, "SELF")
        if existing is not None:
            return existing, False
        now = datetime.now(timezone.utc)
        inspection = Inspection(
            claim_id=claim_id,
            surveyor_id=None,
            inspection_type="SELF",
            inspection_date=now,
            status="IN_PROGRESS",
        )
        self.db.add(inspection)
        self.db.flush()
        EventService(self.db).record(
            claim,
            "SELF_INSPECTION_STARTED",
            actor,
            details={"inspection_id": inspection.id},
            internal=True,
        )
        self.sync_claim_status(claim_id, actor)
        self.db.commit()
        self.db.refresh(inspection)
        return inspection, True

    def checklist(self, inspection_id: int) -> dict:
        inspection = self.get_inspection(inspection_id)
        rows = (
            self.db.query(ClaimEvidence.id, ClaimEvidence.angle)
            .filter(
                ClaimEvidence.inspection_id == inspection_id,
                ClaimEvidence.status == "UPLOADED",
            )
            .order_by(ClaimEvidence.id)
            .all()
        )
        by_angle: dict[str, list[int]] = {}
        for evidence_id, angle in rows:
            by_angle.setdefault(angle or "OTHER", []).append(evidence_id)
        items = [
            {
                "angle": angle,
                "required": True,
                "evidence_ids": by_angle.get(angle, []),
                "done": bool(by_angle.get(angle)),
            }
            for angle in SELF_INSPECTION_ANGLES
        ]
        items += [
            {"angle": angle, "required": False, "evidence_ids": ids, "done": True}
            for angle, ids in by_angle.items()
            if angle not in SELF_INSPECTION_ANGLES
        ]
        return {
            "inspection_id": inspection.id,
            "inspection_type": inspection.inspection_type,
            "status": inspection.status,
            "items": items,
            "complete": all(item["done"] for item in items if item["required"]),
        }

    def submit_self_inspection(self, inspection_id: int, actor: User) -> Inspection:
        inspection = self.get_inspection(inspection_id)
        if inspection.inspection_type != "SELF":
            raise ConflictError("Only self-inspections are submitted by the customer")
        if inspection.status != "IN_PROGRESS":
            raise ConflictError(f"This self-inspection is already {inspection.status.lower()}")
        checklist = self.checklist(inspection_id)
        missing = [item["angle"] for item in checklist["items"] if item["required"] and not item["done"]]
        if missing:
            raise ValidationError("Photos still needed: " + ", ".join(missing))
        inspection.status = "SUBMITTED"
        EventService(self.db).record(
            inspection.claim_id,
            "SELF_INSPECTION_SUBMITTED",
            actor,
            from_status="IN_PROGRESS",
            to_status="SUBMITTED",
            details={"inspection_id": inspection.id},
            notify=[OFFICERS],
        )
        self.db.commit()
        self.db.refresh(inspection)
        return inspection

    # Remote inspection requests and assignment ----------------------------

    @staticmethod
    def _check_start(scheduled_start: datetime | None) -> datetime | None:
        if scheduled_start is None:
            return None
        if scheduled_start.tzinfo is None:
            scheduled_start = scheduled_start.replace(tzinfo=timezone.utc)
        if scheduled_start < datetime.now(timezone.utc) - timedelta(minutes=5):
            raise ValidationError("The scheduled time cannot be in the past")
        return scheduled_start

    def request_remote_inspection(self, claim_id: int, data, actor: User) -> Inspection:
        claim = self._open_claim(claim_id)
        if self._active_of_type(claim_id, "REMOTE") is not None:
            raise ConflictError("This claim already has an open video inspection")
        scheduled_start = self._check_start(data.scheduled_start)
        if (data.surveyor_id is None) != (scheduled_start is None):
            raise ValidationError("Give both a surveyor and a start time, or neither")

        surveyor = None
        if data.surveyor_id is not None:
            surveyor = self.surveyor_repository.get_by_id(data.surveyor_id)
            if surveyor is None:
                raise NotFoundError("Surveyor not found")
            self.ensure_assignable(surveyor)

        inspection = Inspection(
            claim_id=claim_id,
            surveyor_id=surveyor.id if surveyor else None,
            inspection_type="REMOTE",
            inspection_date=scheduled_start or datetime.now(timezone.utc),
            scheduled_start=scheduled_start,
            remarks=data.notes,
            status="SCHEDULED" if surveyor else "REQUESTED",
        )
        self.db.add(inspection)
        self.db.flush()
        if surveyor is not None:
            self.occupy(surveyor)
        events = EventService(self.db)
        events.record(
            claim,
            "REMOTE_INSPECTION_REQUESTED",
            actor,
            details={"inspection_id": inspection.id, "scheduled_start": scheduled_start},
            notify=[CUSTOMER],
        )
        if surveyor is not None:
            events.record(
                claim,
                "INSPECTION_ASSIGNED",
                actor,
                details={"inspection_id": inspection.id, "inspection_type": "REMOTE"},
                notify=[SURVEYOR],
                surveyor_id=surveyor.id,
            )
        self.sync_claim_status(claim_id, actor)
        self.db.commit()
        self.db.refresh(inspection)
        return inspection

    def assign(self, inspection_id: int, data, actor: User) -> Inspection:
        inspection = self.get_inspection(inspection_id)
        if inspection.status not in INSPECTION_ACTIVE_STATUSES:
            raise ConflictError("A finished inspection cannot be reassigned")
        if inspection.inspection_type == "SELF" and inspection.status != "SUBMITTED":
            raise ConflictError("A self-inspection can be assigned for review once submitted")
        surveyor = self.surveyor_repository.get_by_id(data.surveyor_id)
        if surveyor is None:
            raise NotFoundError("Surveyor not found")
        scheduled_start = self._check_start(data.scheduled_start)
        if (
            inspection.inspection_type == "REMOTE"
            and scheduled_start is None
            and inspection.scheduled_start is None
        ):
            raise ValidationError("A video inspection needs a start time")

        previous_status = inspection.status
        previous_surveyor = inspection.surveyor_id
        if surveyor.id != inspection.surveyor_id:
            self.ensure_assignable(surveyor)
            if inspection.surveyor_id is not None:
                self.release(self.surveyor_repository.get_by_id(inspection.surveyor_id))
            self.occupy(surveyor)
            inspection.surveyor_id = surveyor.id
        if scheduled_start is not None:
            inspection.scheduled_start = scheduled_start
            inspection.inspection_date = scheduled_start
        if inspection.status == "REQUESTED":
            inspection.status = "SCHEDULED"
        self.db.flush()
        self.record_changes(inspection, previous_status, previous_surveyor, actor)
        self.db.commit()
        self.db.refresh(inspection)
        return inspection
