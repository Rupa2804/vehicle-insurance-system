"""Claim evidence (photos, videos, documents) and evidence requests."""

from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from app.config.settings import settings
from app.models.claim import Claim
from app.models.claim_evidence import ClaimEvidence
from app.models.evidence_request import EvidenceRequest
from app.models.inspection import Inspection
from app.models.user import User
from app.services.event_service import (
    CUSTOMER,
    OFFICERS,
    SURVEYOR,
    EventService,
)
from app.services.storage_service import EvidenceStorage, StorageError
from app.utils.exceptions import ConflictError, NotFoundError, ValidationError

# category -> content type -> file extension
ALLOWED_TYPES: dict[str, dict[str, str]] = {
    "PHOTO": {
        "image/jpeg": "jpg",
        "image/png": "png",
        "image/webp": "webp",
        "image/heic": "heic",
    },
    "VIDEO": {"video/mp4": "mp4", "video/quicktime": "mov"},
    "DOCUMENT": {"application/pdf": "pdf"},
}

ANGLES = ("FRONT", "REAR", "LEFT", "RIGHT", "CLOSE_UP", "INTERIOR", "ODOMETER", "OTHER")

# Evidence can no longer be added once a claim reaches these statuses.
_CLOSED_CLAIM_STATUSES = {"REJECTED", "SETTLED"}
# Statuses that count toward the per-claim file cap.
_COUNTED_STATUSES = {"PENDING_UPLOAD", "UPLOADED"}


def max_bytes(category: str) -> int:
    return {
        "PHOTO": settings.EVIDENCE_MAX_PHOTO_BYTES,
        "VIDEO": settings.EVIDENCE_MAX_VIDEO_BYTES,
        "DOCUMENT": settings.EVIDENCE_MAX_DOCUMENT_BYTES,
    }[category]


def matches_signature(content_type: str, head: bytes) -> bool:
    """Check a file's first bytes against its declared type."""
    if content_type == "image/jpeg":
        return head.startswith(b"\xff\xd8\xff")
    if content_type == "image/png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if content_type in {"image/heic", "video/mp4", "video/quicktime"}:
        return head[4:8] == b"ftyp"
    if content_type == "application/pdf":
        return head.startswith(b"%PDF")
    return False


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class EvidenceService:

    def __init__(self, db: Session, storage: EvidenceStorage | None = None):
        self.db = db
        self.storage = storage
        self.events = EventService(db)

    # Lookups --------------------------------------------------------------

    def _claim(self, claim_id: int) -> Claim:
        claim = self.db.get(Claim, claim_id)
        if claim is None:
            raise NotFoundError("Claim not found")
        return claim

    def get_evidence(self, claim_id: int, evidence_id: int) -> ClaimEvidence:
        evidence = self.db.get(ClaimEvidence, evidence_id)
        if evidence is None or evidence.claim_id != claim_id:
            raise NotFoundError("Evidence not found")
        return evidence

    def list_evidence(self, claim_id: int) -> list[ClaimEvidence]:
        self._claim(claim_id)
        return (
            self.db.query(ClaimEvidence)
            .filter(
                ClaimEvidence.claim_id == claim_id,
                ClaimEvidence.status == "UPLOADED",
            )
            .order_by(ClaimEvidence.created_at, ClaimEvidence.id)
            .all()
        )

    # Upload ----------------------------------------------------------------

    def request_upload(self, claim_id: int, user: User, data) -> tuple[ClaimEvidence, str]:
        claim = self._claim(claim_id)
        if claim.status in _CLOSED_CLAIM_STATUSES:
            raise ConflictError(f"Evidence cannot be added to a {claim.status.lower()} claim")

        extension = ALLOWED_TYPES.get(data.category, {}).get(data.content_type)
        if extension is None:
            raise ValidationError(
                f"{data.content_type} is not an allowed {data.category.lower()} type"
            )
        limit = max_bytes(data.category)
        if data.size_bytes > limit:
            raise ValidationError(
                f"{data.category.title()} files must be {limit // (1024 * 1024)} MB or smaller"
            )

        count = (
            self.db.query(ClaimEvidence)
            .filter(
                ClaimEvidence.claim_id == claim_id,
                ClaimEvidence.status.in_(_COUNTED_STATUSES),
            )
            .count()
        )
        if count >= settings.EVIDENCE_MAX_FILES_PER_CLAIM:
            raise ConflictError(
                f"A claim can hold at most {settings.EVIDENCE_MAX_FILES_PER_CLAIM} files"
            )

        if data.inspection_id is not None:
            inspection = self.db.get(Inspection, data.inspection_id)
            if inspection is None or inspection.claim_id != claim_id:
                raise NotFoundError("Inspection not found")
            if inspection.status not in {"REQUESTED", "SCHEDULED", "IN_PROGRESS"}:
                raise ConflictError("Photos can no longer be added to this inspection")
        if data.evidence_request_id is not None:
            request = self.db.get(EvidenceRequest, data.evidence_request_id)
            if request is None or request.claim_id != claim_id:
                raise NotFoundError("Evidence request not found")
            if request.status != "OPEN":
                raise ConflictError("This evidence request is closed")

        storage_path = f"claims/{claim_id}/{uuid4().hex}.{extension}"
        evidence = ClaimEvidence(
            claim_id=claim_id,
            inspection_id=data.inspection_id,
            evidence_request_id=data.evidence_request_id,
            uploaded_by_user_id=user.id,
            category=data.category,
            angle=data.angle,
            storage_path=storage_path,
            original_filename=data.filename,
            content_type=data.content_type,
            size_bytes=data.size_bytes,
            status="PENDING_UPLOAD",
        )
        self.db.add(evidence)
        self.db.flush()
        try:
            upload_url = self.storage.create_upload_url(storage_path)
        except StorageError as exc:
            self.db.rollback()
            raise ConflictError("Storage is unavailable; please try again") from exc
        self.db.commit()
        self.db.refresh(evidence)
        return evidence, upload_url

    def confirm_upload(self, claim_id: int, evidence_id: int, user: User) -> ClaimEvidence:
        evidence = self.get_evidence(claim_id, evidence_id)
        if evidence.uploaded_by_user_id != user.id:
            raise NotFoundError("Evidence not found")
        if evidence.status == "UPLOADED":
            return evidence
        if evidence.status != "PENDING_UPLOAD":
            raise ConflictError("This upload can no longer be confirmed")
        window = timedelta(seconds=settings.EVIDENCE_UPLOAD_WINDOW_SECONDS)
        if datetime.now(timezone.utc) - _aware(evidence.created_at) > window:
            evidence.status = "REJECTED"
            self.db.commit()
            raise ConflictError("The upload window has expired; please upload again")

        stored = self.storage.object_info(evidence.storage_path)
        if stored is None:
            raise ValidationError("The file has not been uploaded yet")

        problem = None
        if stored.size_bytes != evidence.size_bytes:
            problem = "The uploaded file size does not match"
        elif stored.content_type and stored.content_type != evidence.content_type:
            problem = "The uploaded file type does not match"
        elif not matches_signature(evidence.content_type, self.storage.read_head(evidence.storage_path)):
            problem = "The file content does not match its type"
        if problem:
            evidence.status = "REJECTED"
            self.db.commit()
            try:
                self.storage.delete([evidence.storage_path])
            except StorageError:
                pass  # the cleanup job removes it later
            raise ValidationError(problem)

        evidence.status = "UPLOADED"
        evidence.uploaded_at = datetime.now(timezone.utc)
        claim = self._claim(claim_id)
        assigned = (
            self.db.query(Inspection.id)
            .filter(Inspection.claim_id == claim_id, Inspection.surveyor_id.isnot(None))
            .first()
        )
        self.events.record(
            claim,
            "EVIDENCE_UPLOADED",
            user,
            details={
                "evidence_id": evidence.id,
                "category": evidence.category.lower(),
                "angle": evidence.angle,
            },
            notify=[SURVEYOR] if assigned else [OFFICERS],
        )
        self.db.commit()
        self.db.refresh(evidence)
        return evidence

    def download_url(self, claim_id: int, evidence_id: int) -> tuple[str, int]:
        evidence = self.get_evidence(claim_id, evidence_id)
        if evidence.status != "UPLOADED":
            raise NotFoundError("Evidence not found")
        expires = settings.EVIDENCE_DOWNLOAD_URL_SECONDS
        # Documents download as attachments; photos and video display inline.
        name = evidence.original_filename if evidence.category == "DOCUMENT" else None
        try:
            url = self.storage.create_download_url(evidence.storage_path, expires, name)
        except StorageError as exc:
            raise ConflictError("Storage is unavailable; please try again") from exc
        return url, expires

    def delete_evidence(self, claim_id: int, evidence_id: int, user: User) -> ClaimEvidence:
        evidence = self.get_evidence(claim_id, evidence_id)
        if evidence.status == "DELETED":
            raise NotFoundError("Evidence not found")
        if user.role != "ADMIN":
            if evidence.uploaded_by_user_id != user.id:
                raise NotFoundError("Evidence not found")
            if evidence.inspection_id is not None:
                inspection = self.db.get(Inspection, evidence.inspection_id)
                if inspection is not None and inspection.status not in {"REQUESTED", "IN_PROGRESS"}:
                    raise ConflictError("Evidence from a submitted inspection cannot be deleted")
            if evidence.evidence_request_id is not None:
                request = self.db.get(EvidenceRequest, evidence.evidence_request_id)
                if request is not None and request.status != "OPEN":
                    raise ConflictError("Evidence for a closed request cannot be deleted")
        evidence.status = "DELETED"
        evidence.deleted_at = datetime.now(timezone.utc)
        self.events.record(
            evidence.claim_id,
            "EVIDENCE_DELETED",
            user,
            details={"evidence_id": evidence.id},
            internal=True,
        )
        self.db.commit()
        return evidence

    # Evidence requests ------------------------------------------------------

    def get_request(self, request_id: int) -> EvidenceRequest:
        request = self.db.get(EvidenceRequest, request_id)
        if request is None:
            raise NotFoundError("Evidence request not found")
        return request

    def list_requests(self, claim_id: int) -> list[EvidenceRequest]:
        self._claim(claim_id)
        return (
            self.db.query(EvidenceRequest)
            .filter(EvidenceRequest.claim_id == claim_id)
            .order_by(EvidenceRequest.created_at.desc(), EvidenceRequest.id.desc())
            .all()
        )

    def create_request(self, claim_id: int, user: User, data) -> EvidenceRequest:
        claim = self._claim(claim_id)
        if claim.status not in {"SUBMITTED", "UNDER_REVIEW", "INSPECTION_PENDING", "INFO_REQUESTED"}:
            raise ConflictError(
                f"Evidence cannot be requested for a claim in status {claim.status}"
            )
        if data.inspection_id is not None:
            inspection = self.db.get(Inspection, data.inspection_id)
            if inspection is None or inspection.claim_id != claim_id:
                raise NotFoundError("Inspection not found")
        if data.due_date is not None and data.due_date < date.today():
            raise ValidationError("The due date cannot be in the past")

        if claim.status == "INFO_REQUESTED":
            open_request = (
                self.db.query(EvidenceRequest)
                .filter(
                    EvidenceRequest.claim_id == claim_id,
                    EvidenceRequest.status == "OPEN",
                    EvidenceRequest.previous_claim_status.isnot(None),
                )
                .first()
            )
            previous = open_request.previous_claim_status if open_request else "UNDER_REVIEW"
        else:
            previous = claim.status

        request = EvidenceRequest(
            claim_id=claim_id,
            inspection_id=data.inspection_id,
            requested_by_user_id=user.id,
            message=data.message,
            required_angles=list(dict.fromkeys(data.required_angles)),
            due_date=data.due_date,
            previous_claim_status=previous,
        )
        self.db.add(request)
        self.db.flush()
        if claim.status != "INFO_REQUESTED":
            claim.status = "INFO_REQUESTED"
        self.events.record(
            claim,
            "EVIDENCE_REQUESTED",
            user,
            from_status=previous,
            to_status="INFO_REQUESTED",
            details={
                "request_id": request.id,
                "message": data.message,
                "required_angles": request.required_angles,
            },
            notify=[CUSTOMER],
        )
        self.db.commit()
        self.db.refresh(request)
        return request

    def _close(self, request: EvidenceRequest, user: User, outcome: str) -> EvidenceRequest:
        request.status = outcome.upper()
        if outcome == "fulfilled":
            request.fulfilled_at = datetime.now(timezone.utc)
        self.db.flush()
        claim = self._claim(request.claim_id)
        still_open = (
            self.db.query(EvidenceRequest.id)
            .filter(
                EvidenceRequest.claim_id == claim.id,
                EvidenceRequest.status == "OPEN",
            )
            .first()
        )
        restored = None
        if still_open is None and claim.status == "INFO_REQUESTED":
            restored = request.previous_claim_status or "UNDER_REVIEW"
            claim.status = restored
        self.events.record(
            claim,
            "EVIDENCE_REQUEST_CLOSED",
            user,
            from_status="INFO_REQUESTED" if restored else None,
            to_status=restored,
            details={"request_id": request.id, "outcome": outcome},
            notify=[OFFICERS, SURVEYOR] if outcome == "fulfilled" else [CUSTOMER],
        )
        self.db.commit()
        self.db.refresh(request)
        return request

    def fulfil_request(self, request_id: int, user: User) -> EvidenceRequest:
        request = self.get_request(request_id)
        if request.status != "OPEN":
            raise ConflictError("This evidence request is already closed")
        supplied = {
            row[0]
            for row in self.db.query(ClaimEvidence.angle)
            .filter(
                ClaimEvidence.evidence_request_id == request.id,
                ClaimEvidence.status == "UPLOADED",
            )
            .all()
        }
        has_any = (
            self.db.query(ClaimEvidence.id)
            .filter(
                ClaimEvidence.evidence_request_id == request.id,
                ClaimEvidence.status == "UPLOADED",
            )
            .first()
            is not None
        )
        missing = [angle for angle in request.required_angles if angle not in supplied]
        if missing:
            raise ValidationError("Still missing: " + ", ".join(missing))
        if not has_any:
            raise ValidationError("Upload at least one file for this request first")
        return self._close(request, user, "fulfilled")

    def cancel_request(self, request_id: int, user: User) -> EvidenceRequest:
        request = self.get_request(request_id)
        if request.status != "OPEN":
            raise ConflictError("This evidence request is already closed")
        if user.role == "SURVEYOR" and request.requested_by_user_id != user.id:
            raise ConflictError("Only the requester or a claims officer can cancel this request")
        return self._close(request, user, "cancelled")
