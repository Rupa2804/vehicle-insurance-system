from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.permissions import authorize_request
from app.config.settings import settings
from app.database.database import get_db
from app.models.user import User
from app.schemas.evidence import (
    EvidenceRequestCreate,
    EvidenceRequestResponse,
    EvidenceResponse,
    EvidenceUploadRequest,
    EvidenceUploadTicket,
    SignedUrl,
)
from app.services.evidence_service import EvidenceService
from app.services.storage_service import EvidenceStorage, get_storage

router = APIRouter(
    tags=["Evidence"],
    dependencies=[Depends(authorize_request)],
)


@router.post(
    "/claims/{claim_id}/evidence/upload-url",
    response_model=EvidenceUploadTicket,
    status_code=status.HTTP_201_CREATED,
    summary="Start an evidence upload",
    description=(
        "Validates type, size and the per-claim limit, records the file as "
        "PENDING_UPLOAD and returns a signed URL. PUT the file to that URL "
        "with its Content-Type, then call confirm."
    ),
)
def request_upload(
    claim_id: int,
    data: EvidenceUploadRequest,
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
    storage: EvidenceStorage = Depends(get_storage),
):
    evidence, url = EvidenceService(db, storage).request_upload(claim_id, user, data)
    return EvidenceUploadTicket(
        evidence=evidence,
        upload_url=url,
        expires_in=settings.EVIDENCE_UPLOAD_WINDOW_SECONDS,
    )


@router.post(
    "/claims/{claim_id}/evidence/{evidence_id}/confirm",
    response_model=EvidenceResponse,
)
def confirm_upload(
    claim_id: int,
    evidence_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
    storage: EvidenceStorage = Depends(get_storage),
):
    return EvidenceService(db, storage).confirm_upload(claim_id, evidence_id, user)


@router.get("/claims/{claim_id}/evidence", response_model=list[EvidenceResponse])
def list_evidence(claim_id: int, db: Session = Depends(get_db)):
    return EvidenceService(db).list_evidence(claim_id)


@router.get("/claims/{claim_id}/evidence/{evidence_id}/url", response_model=SignedUrl)
def evidence_url(
    claim_id: int,
    evidence_id: int,
    db: Session = Depends(get_db),
    storage: EvidenceStorage = Depends(get_storage),
):
    url, expires = EvidenceService(db, storage).download_url(claim_id, evidence_id)
    return SignedUrl(url=url, expires_in=expires)


@router.delete(
    "/claims/{claim_id}/evidence/{evidence_id}", response_model=EvidenceResponse
)
def delete_evidence(
    claim_id: int,
    evidence_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
):
    return EvidenceService(db).delete_evidence(claim_id, evidence_id, user)


@router.post(
    "/claims/{claim_id}/evidence-requests",
    response_model=EvidenceRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_evidence_request(
    claim_id: int,
    data: EvidenceRequestCreate,
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
):
    return EvidenceService(db).create_request(claim_id, user, data)


@router.get(
    "/claims/{claim_id}/evidence-requests",
    response_model=list[EvidenceRequestResponse],
)
def list_evidence_requests(claim_id: int, db: Session = Depends(get_db)):
    return EvidenceService(db).list_requests(claim_id)


@router.post(
    "/evidence-requests/{request_id}/fulfil", response_model=EvidenceRequestResponse
)
def fulfil_evidence_request(
    request_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
):
    return EvidenceService(db).fulfil_request(request_id, user)


@router.post(
    "/evidence-requests/{request_id}/cancel", response_model=EvidenceRequestResponse
)
def cancel_evidence_request(
    request_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(authorize_request),
):
    return EvidenceService(db).cancel_request(request_id, user)
