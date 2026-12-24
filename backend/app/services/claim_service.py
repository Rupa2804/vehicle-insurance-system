from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.accident import Accident
from app.models.policy import Policy
from app.models.settlement import Settlement
from app.models.vehicle import Vehicle
from app.models.user import User
from app.repositories.claim_repository import ClaimRepository
from app.services.event_service import CUSTOMER, OFFICERS, EventService
from app.schemas.claim import ClaimCreate, ClaimStatusUpdate, ClaimUpdate
from app.utils.exceptions import ConflictError, NotFoundError, ValidationError
from app.utils.statuses import CLAIM_LOCKED_STATUSES, CLAIM_MANUAL_TRANSITIONS


class ClaimService:

    def __init__(self, db: Session):
        self.repository = ClaimRepository(db)
        self.db = db

    def create_claim(self, data: ClaimCreate, actor: User | None = None):
        claim_data = data.model_dump()
        policy = self.db.get(Policy, data.policy_id)
        if policy is None:
            raise NotFoundError("Policy not found")

        vehicle = self.db.get(Vehicle, data.vehicle_id)
        if vehicle is None:
            raise NotFoundError("Vehicle not found")

        accident = self.db.get(Accident, data.accident_id)
        if accident is None:
            raise NotFoundError("Accident not found")

        if policy.vehicle_id != vehicle.id:
            raise ValidationError("The vehicle is not covered by this policy")
        if accident.vehicle_id != vehicle.id:
            raise ValidationError(
                "The accident does not belong to this vehicle"
            )
        if accident.customer_id != policy.customer_id:
            raise ValidationError(
                "The accident was reported by a different customer"
            )
        self._verify_coverage(policy, accident, data.claimed_amount)

        claim_data["customer_id"] = policy.customer_id

        claim_data["claim_number"] = (
            f"CLM-{datetime.now(timezone.utc).strftime('%Y%m%d')}-"
            f"{uuid4().hex[:8].upper()}"
        )

        claim = self.repository.create(claim_data)
        EventService(self.db).record(
            claim,
            "CLAIM_SUBMITTED",
            actor,
            to_status=claim.status,
            details={"claimed_amount": claim.claimed_amount, "claim_type": claim.claim_type},
            notify=[OFFICERS],
        )
        self.db.commit()
        self.db.refresh(claim)

        return claim

    @staticmethod
    def _verify_coverage(policy: Policy, accident: Accident, claimed_amount) -> None:
        """Reject claims the policy cannot cover."""
        if str(policy.status).lower() != "active":
            raise ValidationError("The policy is not active")
        if not policy.start_date <= accident.accident_date <= policy.end_date:
            raise ValidationError(
                "The accident date is outside the policy period"
            )
        if claimed_amount > policy.coverage_limit:
            raise ValidationError(
                "The claimed amount exceeds the policy coverage limit"
            )

    def get_claim(self, claim_id: int):
        claim = self.repository.get_by_id(claim_id)

        if not claim:
            raise NotFoundError("Claim not found")

        return claim

    def get_all_claims(self, skip: int = 0, limit: int = 100):
        if skip < 0 or limit < 1 or limit > 100:
            raise ValueError(
                "skip must be non-negative and limit must be between 1 and 100"
            )

        return self.repository.get_all(skip=skip, limit=limit)

    def update_claim(self, claim_id: int, data: ClaimUpdate, actor: User | None = None):
        claim = self.repository.get_by_id(claim_id)

        if not claim:
            raise NotFoundError("Claim not found")

        if claim.status in CLAIM_LOCKED_STATUSES:
            raise ConflictError(
                f"A claim in status {claim.status} can no longer be edited"
            )

        update_data = data.model_dump(exclude_unset=True)
        if update_data.get("claimed_amount") is not None:
            policy = self.db.get(Policy, claim.policy_id)
            if policy is not None and update_data["claimed_amount"] > policy.coverage_limit:
                raise ValidationError(
                    "The claimed amount exceeds the policy coverage limit"
                )
        claim = self.repository.update(claim, update_data)
        EventService(self.db).record(
            claim,
            "CLAIM_UPDATED",
            actor,
            details={"fields": sorted(update_data)},
            internal=True,
        )

        self.db.commit()
        self.db.refresh(claim)

        return claim

    def update_claim_status(
        self, claim_id: int, data: ClaimStatusUpdate, actor: User | None = None
    ):
        claim = self.repository.get_by_id(claim_id)
        if not claim:
            raise NotFoundError("Claim not found")

        if data.status not in CLAIM_MANUAL_TRANSITIONS.get(claim.status, set()):
            raise ConflictError(
                f"Cannot change claim status from {claim.status} to {data.status}"
            )

        if data.status == "APPROVED":
            self._ensure_ready_for_approval(claim_id)
        if data.status == "REJECTED" and not (data.reason and data.reason.strip()):
            raise ValidationError("Give a reason when rejecting a claim")

        previous = claim.status
        claim.status = data.status
        event_type = {
            "APPROVED": "CLAIM_APPROVED",
            "REJECTED": "CLAIM_REJECTED",
        }.get(data.status, "CLAIM_STATUS_CHANGED")
        EventService(self.db).record(
            claim,
            event_type,
            actor,
            from_status=previous,
            to_status=data.status,
            details={"reason": data.reason} if data.reason else {},
            notify=[CUSTOMER],
        )
        self.db.commit()
        self.db.refresh(claim)
        return claim

    def _ensure_ready_for_approval(self, claim_id: int) -> None:
        """A claim is approved only after professional review.

        It needs a completed inspection carried out or reviewed by a surveyor
        and at least one damage assessment approved by a claims officer.
        A customer self-inspection alone is never enough.
        """
        from app.models.damage_assessment import DamageAssessment
        from app.models.inspection import Inspection

        inspected = (
            self.db.query(Inspection.id)
            .filter(
                Inspection.claim_id == claim_id,
                Inspection.status == "COMPLETED",
                Inspection.surveyor_id.isnot(None),
            )
            .first()
        )
        if inspected is None:
            raise ConflictError(
                "A claim can be approved only after a surveyor completes an inspection"
            )
        assessed = (
            self.db.query(DamageAssessment.id)
            .filter(
                DamageAssessment.claim_id == claim_id,
                DamageAssessment.approved_cost.isnot(None),
            )
            .first()
        )
        if assessed is None:
            raise ConflictError(
                "A claim can be approved only after a damage assessment is approved"
            )

    def delete_claim(self, claim_id: int):
        claim = self.repository.get_by_id(claim_id)

        if not claim:
            raise NotFoundError("Claim not found")

        if self.db.query(Settlement.id).filter(
            Settlement.claim_id == claim_id
        ).first():
            raise ConflictError(
                "Cannot delete a claim that has a settlement"
            )

        # Admin-only removal of a claim nothing else depends on (inspections,
        # assessments and evidence still block it through foreign keys). Its
        # own audit events and notifications go with it.
        from app.models.claim_event import ClaimEvent
        from app.models.notification import Notification

        self.db.query(Notification).filter(Notification.claim_id == claim_id).delete()
        self.db.query(ClaimEvent).filter(ClaimEvent.claim_id == claim_id).delete()
        self.repository.delete(claim)
        self.db.commit()

        return {"message": "Claim deleted successfully"}