from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.utils.statuses import InspectionStatus


class InspectionBase(BaseModel):
    claim_id: int = Field(gt=0)
    surveyor_id: int = Field(gt=0)
    inspection_date: datetime
    vehicle_condition: str | None = None
    damage_summary: str | None = None
    estimated_cost: Decimal | None = Field(default=None, ge=0)
    remarks: str | None = None


class InspectionCreate(InspectionBase):
    pass


class InspectionUpdate(BaseModel):
    surveyor_id: int | None = Field(default=None, gt=0)
    inspection_date: datetime | None = None
    vehicle_condition: str | None = None
    damage_summary: str | None = None
    estimated_cost: Decimal | None = Field(default=None, ge=0)
    remarks: str | None = None
    status: InspectionStatus | None = None


class InspectionResponse(InspectionBase):
    id: int
    surveyor_id: int | None
    inspection_type: str
    scheduled_start: datetime | None = None
    completed_at: datetime | None = None
    findings_summary: str | None = None
    recommendation: str | None = None
    status: str

    model_config = ConfigDict(from_attributes=True)

# Digital inspection workflow -------------------------------------------------

InspectionRecommendation = Literal["APPROVE_REPAIR", "TOTAL_LOSS", "PHYSICAL_REQUIRED"]


class ChecklistItem(BaseModel):
    angle: str
    required: bool
    evidence_ids: list[int]
    done: bool


class InspectionChecklist(BaseModel):
    inspection_id: int
    inspection_type: str
    status: str
    items: list[ChecklistItem]
    complete: bool


class RemoteInspectionRequest(BaseModel):
    surveyor_id: int | None = Field(default=None, gt=0)
    scheduled_start: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)


class InspectionAssign(BaseModel):
    surveyor_id: int = Field(gt=0)
    scheduled_start: datetime | None = None


class FindingCreate(BaseModel):
    component: str = Field(min_length=1, max_length=100)
    damage_type: str = Field(min_length=1, max_length=100)
    severity: Literal["LOW", "MODERATE", "HIGH", "SEVERE"]
    repair_action: Literal["REPAIR", "REPLACE"]
    estimated_cost: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    notes: str | None = Field(default=None, max_length=2000)
    evidence_id: int | None = Field(default=None, gt=0)


class FindingUpdate(BaseModel):
    component: str | None = Field(default=None, min_length=1, max_length=100)
    damage_type: str | None = Field(default=None, min_length=1, max_length=100)
    severity: Literal["LOW", "MODERATE", "HIGH", "SEVERE"] | None = None
    repair_action: Literal["REPAIR", "REPLACE"] | None = None
    estimated_cost: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    notes: str | None = Field(default=None, max_length=2000)
    evidence_id: int | None = Field(default=None, gt=0)


class FindingResponse(BaseModel):
    id: int
    inspection_id: int
    component: str
    damage_type: str
    severity: str
    repair_action: str
    estimated_cost: Decimal
    notes: str | None
    evidence_id: int | None

    model_config = ConfigDict(from_attributes=True)


class InspectionReport(BaseModel):
    findings_summary: str = Field(min_length=3, max_length=5000)
    recommendation: InspectionRecommendation
    vehicle_condition: str | None = Field(default=None, max_length=100)
