"""Self-inspection, video inspection requests, assignment, findings and reports."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.auth.permissions import authorize_request
from app.database.database import get_db
from app.models.user import User
from app.schemas.inspection import (
    FindingCreate,
    FindingResponse,
    FindingUpdate,
    InspectionAssign,
    InspectionChecklist,
    InspectionReport,
    InspectionResponse,
    RemoteInspectionRequest,
)
from app.services.inspection_report_service import InspectionReportService
from app.services.inspection_service import InspectionService

router = APIRouter(
    tags=["Inspection workflow"],
    dependencies=[Depends(authorize_request)],
)


@router.post(
    "/claims/{claim_id}/self-inspection",
    response_model=InspectionResponse,
    status_code=status.HTTP_201_CREATED,
    description=(
        "Start a guided photo self-inspection. Returns the open one (200) if it "
        "already exists. A self-inspection never approves a claim: a surveyor "
        "reviews it."
    ),
)
def start_self_inspection(
    claim_id: int,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
):
    inspection, created = InspectionService(db).start_self_inspection(claim_id, user)
    if not created:
        response.status_code = status.HTTP_200_OK
    return inspection


@router.get("/inspections/{inspection_id}/checklist", response_model=InspectionChecklist)
def get_checklist(inspection_id: int, db: Session = Depends(get_db)):
    return InspectionService(db).checklist(inspection_id)


@router.post("/inspections/{inspection_id}/submit", response_model=InspectionResponse)
def submit_self_inspection(
    inspection_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
):
    return InspectionService(db).submit_self_inspection(inspection_id, user)


@router.post(
    "/claims/{claim_id}/remote-inspection-requests",
    response_model=InspectionResponse,
    status_code=status.HTTP_201_CREATED,
)
def request_remote_inspection(
    claim_id: int,
    data: RemoteInspectionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
):
    return InspectionService(db).request_remote_inspection(claim_id, data, user)


@router.post("/inspections/{inspection_id}/assign", response_model=InspectionResponse)
def assign_inspection(
    inspection_id: int,
    data: InspectionAssign,
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
):
    return InspectionService(db).assign(inspection_id, data, user)


@router.get("/inspections/{inspection_id}/findings", response_model=list[FindingResponse])
def list_findings(inspection_id: int, db: Session = Depends(get_db)):
    return InspectionReportService(db).list_findings(inspection_id)


@router.post(
    "/inspections/{inspection_id}/findings",
    response_model=FindingResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_finding(inspection_id: int, data: FindingCreate, db: Session = Depends(get_db)):
    return InspectionReportService(db).add_finding(inspection_id, data)


@router.patch(
    "/inspections/{inspection_id}/findings/{finding_id}", response_model=FindingResponse
)
def update_finding(
    inspection_id: int, finding_id: int, data: FindingUpdate, db: Session = Depends(get_db)
):
    return InspectionReportService(db).update_finding(inspection_id, finding_id, data)


@router.delete("/inspections/{inspection_id}/findings/{finding_id}")
def delete_finding(inspection_id: int, finding_id: int, db: Session = Depends(get_db)):
    return InspectionReportService(db).delete_finding(inspection_id, finding_id)


@router.post("/inspections/{inspection_id}/report", response_model=InspectionResponse)
def submit_report(
    inspection_id: int,
    data: InspectionReport,
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
):
    return InspectionReportService(db).submit_report(inspection_id, data, user)
