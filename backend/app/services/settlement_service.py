from decimal import Decimal

from sqlalchemy import func

from app.models.damage_assessment import DamageAssessment
from app.models.policy import Policy
from app.models.user import User
from app.services.event_service import CUSTOMER, EventService
from app.repositories.payment_repository import PaymentRepository
from app.repositories.settlement_repository import SettlementRepository
from app.repositories.claim_repository import ClaimRepository
from app.utils.exceptions import (
    ConflictError,
    NotFoundError,
    ValidationError,
)
from app.utils.statuses import SETTLEMENT_MANUAL_TRANSITIONS, ensure_transition


class SettlementService:

    def __init__(self, db):
        self.db = db
        self.repo = SettlementRepository(db)
        self.claim_repo = ClaimRepository(db)
        self.payment_repo = PaymentRepository(db)

    # Helpers -----------------------------------------------------------------

    def _approved_claim_and_policy(self, claim_id: int):
        claim = self.claim_repo.get_by_id(claim_id)
        if not claim:
            raise NotFoundError("Claim not found")
        if claim.status != "APPROVED":
            raise ConflictError(
                "A settlement can only be linked to an approved claim"
            )
        policy = self.db.get(Policy, claim.policy_id)
        if policy is None:
            raise NotFoundError("Policy not found")
        return claim, policy

    def _approved_assessment_total(self, claim_id: int) -> Decimal | None:
        total = (
            self.db.query(func.sum(DamageAssessment.approved_cost))
            .filter(
                DamageAssessment.claim_id == claim_id,
                DamageAssessment.approved_cost.isnot(None),
            )
            .scalar()
        )
        return Decimal(total) if total is not None else None

    def _resolve_figures(self, claim, policy, values: dict) -> dict:
        """Fill defaults from the policy and refuse more generous values."""
        deductible = values.get("deductible")
        if deductible is None:
            deductible = policy.deductible
        elif deductible < policy.deductible:
            raise ValidationError(
                "Deductible cannot be lower than the policy deductible"
            )

        coverage_limit = values.get("coverage_limit")
        if coverage_limit is None:
            coverage_limit = policy.coverage_limit
        elif coverage_limit > policy.coverage_limit:
            raise ValidationError(
                "Coverage limit cannot exceed the policy coverage limit"
            )

        assessed = self._approved_assessment_total(claim.id)
        approved_amount = values.get("approved_amount")
        if approved_amount is None:
            if assessed is None:
                raise ValidationError(
                    "Approved amount is required when no damage assessment "
                    "has an approved cost"
                )
            approved_amount = assessed
        elif assessed is not None and approved_amount > assessed:
            raise ValidationError(
                "Approved amount cannot exceed the approved damage assessments"
            )

        estimated_amount = values.get("estimated_amount")
        if estimated_amount is None:
            estimated_amount = claim.claimed_amount

        final_amount = min(
            max(approved_amount - deductible, Decimal("0.00")),
            coverage_limit,
        )
        return {
            "estimated_amount": estimated_amount,
            "approved_amount": approved_amount,
            "deductible": deductible,
            "coverage_limit": coverage_limit,
            "final_amount": final_amount,
        }

    # Operations --------------------------------------------------------------

    def create(self, data, actor: User | None = None):
        claim, policy = self._approved_claim_and_policy(data.claim_id)
        if self.repo.get_by_claim_id(data.claim_id):
            raise ConflictError("A settlement already exists for this claim")

        values = self._resolve_figures(
            claim, policy, data.model_dump(exclude_unset=True)
        )
        values["claim_id"] = claim.id
        # New settlements always start as PENDING.
        values["status"] = "PENDING"
        settlement = self.repo.create(values)
        EventService(self.db).record(
            claim,
            "SETTLEMENT_INITIATED",
            actor,
            details={"settlement_id": settlement.id, "final_amount": settlement.final_amount},
            notify=[CUSTOMER],
        )
        return settlement

    def get_by_id(self, settlement_id: int):
        settlement = self.repo.get_by_id(settlement_id)

        if not settlement:
            raise NotFoundError(
                "Settlement not found"
            )

        return settlement

    def get_by_claim_id(self, claim_id: int):
        settlement = self.repo.get_by_claim_id(claim_id)

        if not settlement:
            raise NotFoundError(
                "Settlement not found for this claim"
            )

        return settlement

    def update(self, settlement_id: int, data, actor: User | None = None):
        settlement = self.get_by_id(settlement_id)
        if settlement.status == "PAID":
            raise ConflictError("A paid settlement cannot be changed")

        update_data = data.model_dump(exclude_unset=True)
        update_data.pop("final_amount", None)
        claim_id = update_data.get("claim_id", settlement.claim_id)
        claim, policy = self._approved_claim_and_policy(claim_id)
        existing = self.repo.get_by_claim_id(claim_id)
        if existing is not None and existing.id != settlement_id:
            raise ConflictError("A settlement already exists for this claim")

        status = update_data.pop("status", None)
        if status is not None:
            ensure_transition(
                "settlement",
                settlement.status,
                status,
                SETTLEMENT_MANUAL_TRANSITIONS,
            )

        current = {
            "estimated_amount": settlement.estimated_amount,
            "approved_amount": settlement.approved_amount,
            "deductible": settlement.deductible,
            "coverage_limit": settlement.coverage_limit,
        }
        current.update(
            {key: value for key, value in update_data.items() if value is not None}
        )
        values = self._resolve_figures(claim, policy, current)
        values["claim_id"] = claim.id
        previous_status = settlement.status
        if status is not None:
            values["status"] = status

        settlement = self.repo.update(settlement, values)
        EventService(self.db).record(
            claim,
            "SETTLEMENT_UPDATED",
            actor,
            from_status=previous_status,
            to_status=settlement.status,
            details={"settlement_id": settlement.id, "final_amount": settlement.final_amount},
            internal=True,
        )
        return settlement

    def delete(self, settlement_id: int):
        settlement = self.get_by_id(settlement_id)
        if self.payment_repo.get_by_settlement_id(settlement_id):
            raise ConflictError(
                "Cannot delete a settlement that has payment records"
            )

        self.repo.delete(settlement)

        return {
            "message": "Settlement deleted successfully"
        }
