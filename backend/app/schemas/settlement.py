from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.utils.statuses import SettlementStatus


class SettlementBase(BaseModel):
    claim_id: int = Field(gt=0)
    estimated_amount: Decimal = Field(gt=0)
    approved_amount: Decimal = Field(ge=0)
    deductible: Decimal = Field(ge=0)
    coverage_limit: Decimal = Field(gt=0)
    final_amount: Decimal = Field(ge=0)
    status: str = "PENDING"


class SettlementCreate(BaseModel):
    """Settlement input.

    Omitted figures default from the claim's policy and its approved damage
    assessments. Supplied figures may be stricter than the policy, never more
    generous. ``final_amount`` is always recalculated by the server.
    """

    claim_id: int = Field(gt=0)
    estimated_amount: Decimal | None = Field(default=None, gt=0)
    approved_amount: Decimal | None = Field(default=None, ge=0)
    deductible: Decimal | None = Field(default=None, ge=0)
    coverage_limit: Decimal | None = Field(default=None, gt=0)
    final_amount: Decimal | None = Field(default=None, ge=0)
    status: SettlementStatus | None = None


class SettlementResponse(SettlementBase):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
