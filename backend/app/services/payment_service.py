from datetime import datetime, timezone
from decimal import Decimal

from app.models.claim import Claim
from app.models.user import User
from app.services.event_service import CUSTOMER, FINANCE, EventService
from app.repositories.payment_repository import PaymentRepository
from app.repositories.settlement_repository import SettlementRepository
from app.utils.exceptions import (
    ConflictError,
    NotFoundError,
    ValidationError,
)

# Payments that count against a settlement's final amount.
_COMMITTED_STATUSES = {"PENDING", "PROCESSING", "SUCCESS"}


class PaymentService:
    def __init__(self, db):
        self.db = db
        self.repo = PaymentRepository(db)
        self.settlement_repo = SettlementRepository(db)

    def _total(self, settlement_id: int, statuses: set[str], exclude_id: int | None = None) -> Decimal:
        return sum(
            (
                payment.amount
                for payment in self.repo.get_by_settlement_id(settlement_id)
                if payment.status in statuses and payment.id != exclude_id
            ),
            Decimal("0.00"),
        )

    def _record(self, payment, event_type: str, actor, notify) -> None:
        settlement = self.settlement_repo.get_by_id(payment.settlement_id)
        if settlement is None:
            return
        EventService(self.db).record(
            settlement.claim_id,
            event_type,
            actor,
            details={"payment_id": payment.id, "amount": payment.amount},
            notify=notify,
        )

    def _sync_settlement(self, settlement, actor=None) -> None:
        """Mark the settlement PAID and the claim SETTLED once fully paid."""
        paid = self._total(settlement.id, {"SUCCESS"})
        claim = self.db.get(Claim, settlement.claim_id)
        if paid >= settlement.final_amount and settlement.final_amount > 0:
            settlement.status = "PAID"
            if claim is not None and claim.status == "APPROVED":
                claim.status = "SETTLED"
                EventService(self.db).record(
                    claim, "CLAIM_STATUS_CHANGED", actor,
                    from_status="APPROVED", to_status="SETTLED", notify=[CUSTOMER],
                )
        elif settlement.status == "PAID":
            settlement.status = "PROCESSING"
            if claim is not None and claim.status == "SETTLED":
                claim.status = "APPROVED"
                EventService(self.db).record(
                    claim, "CLAIM_STATUS_CHANGED", actor,
                    from_status="SETTLED", to_status="APPROVED", internal=True,
                )
        self.db.flush()

    def create(self, data):
        if data.amount <= 0:
            raise ValidationError("Payment amount must be greater than zero")

        settlement = self.settlement_repo.get_by_id(data.settlement_id)
        if not settlement:
            raise NotFoundError("Settlement not found")

        existing_payment = self.repo.get_by_transaction_reference(
            data.transaction_reference
        )

        if existing_payment:
            raise ConflictError(
                "Transaction reference already exists"
            )

        if settlement.status in {"PAID", "CANCELLED"}:
            raise ConflictError(
                f"A {settlement.status.lower()} settlement cannot take new payments"
            )

        outstanding = settlement.final_amount - self._total(
            settlement.id, _COMMITTED_STATUSES
        )
        if data.amount > outstanding:
            raise ValidationError(
                f"Payment exceeds the outstanding settlement amount of {outstanding}"
            )

        values = data.model_dump()

        # New payments always start as PENDING
        values["status"] = "PENDING"
        values["paid_at"] = None

        return self.repo.create(values)

    def get_by_id(self, payment_id: int):
        payment = self.repo.get_by_id(payment_id)

        if not payment:
            raise NotFoundError("Payment not found")

        return payment

    def get_by_settlement_id(self, settlement_id: int):
        if not self.settlement_repo.get_by_id(settlement_id):
            raise NotFoundError("Settlement not found")
        return self.repo.get_by_settlement_id(settlement_id)

    def process_payment(self, payment_id: int, actor: User | None = None):
        payment = self.get_by_id(payment_id)

        if payment.status == "SUCCESS":
            raise ConflictError(
                "Payment has already been completed"
            )

        if payment.status == "REFUNDED":
            raise ConflictError(
                "Refunded payment cannot be processed"
            )

        settlement = self.settlement_repo.get_by_id(payment.settlement_id)
        if settlement is not None:
            already_paid = self._total(settlement.id, {"SUCCESS"}, exclude_id=payment.id)
            if already_paid + payment.amount > settlement.final_amount:
                raise ConflictError(
                    "Processing this payment would exceed the settlement amount"
                )

        # Simulated payment processing
        payment = self.repo.update(
            payment,
            {
                "status": "PROCESSING"
            }
        )

        # In the current project we simulate successful payment
        payment = self.repo.update(
            payment,
            {
                "status": "SUCCESS",
                "paid_at": datetime.now(timezone.utc)
            }
        )
        self._record(payment, "PAYMENT_COMPLETED", actor, [CUSTOMER])
        if settlement is not None:
            self._sync_settlement(settlement, actor)

        return payment

    def mark_failed(self, payment_id: int, actor: User | None = None):
        payment = self.get_by_id(payment_id)

        if payment.status == "SUCCESS":
            raise ConflictError(
                "Successful payment cannot be marked as failed"
            )

        payment = self.repo.update(
            payment,
            {
                "status": "FAILED",
                "paid_at": None
            }
        )
        self._record(payment, "PAYMENT_FAILED", actor, [CUSTOMER, FINANCE])

        return payment

    def refund(self, payment_id: int, actor: User | None = None):
        payment = self.get_by_id(payment_id)

        if payment.status != "SUCCESS":
            raise ConflictError(
                "Only successful payments can be refunded"
            )

        payment = self.repo.update(
            payment,
            {
                "status": "REFUNDED"
            }
        )
        self._record(payment, "PAYMENT_REFUNDED", actor, [CUSTOMER])
        settlement = self.settlement_repo.get_by_id(payment.settlement_id)
        if settlement is not None:
            self._sync_settlement(settlement, actor)

        return payment

    def delete(self, payment_id: int):
        payment = self.get_by_id(payment_id)

        self.repo.delete(payment)

        return {
            "message": "Payment deleted successfully"
        }
