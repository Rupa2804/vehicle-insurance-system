from pydantic import BaseModel, ConfigDict, EmailStr, Field


class SurveyorBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    phone: str | None = Field(default=None, pattern=r"^[0-9]{10}$")
    region: str | None = Field(default=None, max_length=100)
    specialization: str | None = Field(default=None, max_length=100)


class SurveyorCreate(SurveyorBase):
    pass


class SurveyorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, pattern=r"^[0-9]{10}$")
    region: str | None = Field(default=None, max_length=100)
    specialization: str | None = Field(default=None, max_length=100)
    availability_status: str | None = Field(default=None, max_length=30)
    max_active_inspections: int | None = Field(default=None, ge=1, le=50)


class SurveyorResponse(SurveyorBase):
    id: int
    availability_status: str
    active_claim_count: int
    max_active_inspections: int

    model_config = ConfigDict(from_attributes=True)