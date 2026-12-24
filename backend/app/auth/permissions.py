from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.auth.security import decode_access_token
from app.database.database import get_db
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)

_ROLE_METHODS: dict[str, dict[str, set[str]]] = {
    "CUSTOMER": {
        "customers": {"GET", "PATCH"},
        "vehicles": {"GET"},
        "policies": {"GET"},
        "accidents": {"GET", "POST"},
        "claims": {"GET", "POST"},
        "inspections": {"GET"},
        "damage-assessments": {"GET"},
        "settlements": {"GET"},
        "payments": {"GET"},
    },
    "AGENT": {
        "customers": {"GET", "POST", "PATCH"},
        "vehicles": {"GET", "POST", "PATCH"},
        "policies": {"GET", "POST", "PATCH"},
        "accidents": {"GET", "POST", "PATCH"},
        "claims": {"GET", "POST"},
    },
    "CLAIMS_OFFICER": {
        "customers": {"GET"},
        "vehicles": {"GET"},
        "policies": {"GET"},
        "accidents": {"GET"},
        "claims": {"GET", "PATCH"},
        "surveyors": {"GET"},
        "inspections": {"GET", "POST", "PATCH"},
        "damage-assessments": {"GET", "POST", "PATCH"},
    },
    "SURVEYOR": {
        "claims": {"GET"},
        "inspections": {"GET", "PATCH"},
        "damage-assessments": {"GET", "POST", "PATCH"},
    },
    "FINANCE": {
        "claims": {"GET"},
        "settlements": {"GET", "POST", "PUT"},
        "payments": {"GET", "POST"},
        "reports": {"GET"},
    },
    "MANAGER": {
        "customers": {"GET"},
        "vehicles": {"GET"},
        "policies": {"GET"},
        "accidents": {"GET"},
        "claims": {"GET"},
        "surveyors": {"GET"},
        "inspections": {"GET"},
        "damage-assessments": {"GET"},
        "settlements": {"GET"},
        "payments": {"GET"},
        "reports": {"GET"},
    },
}

_SPECIAL_OPERATIONS: dict[str, dict[str, set[str]]] = {
    "FINANCE": {
        "payments": {
            "POST /payments/{payment_id}/process",
            "POST /payments/{payment_id}/fail",
            "POST /payments/{payment_id}/refund",
        }
    },
    "CLAIMS_OFFICER": {
        "damage-assessments": {
            "POST /damage-assessments/{assessment_id}/approve",
        }
    },
    "ADMIN": {},
}


_ALL_ROLES = {
    "CUSTOMER", "AGENT", "CLAIMS_OFFICER", "SURVEYOR", "FINANCE", "MANAGER", "ADMIN",
}
_CLAIM_READERS = {"CUSTOMER", "AGENT", "CLAIMS_OFFICER", "SURVEYOR", "FINANCE", "MANAGER"}
_EVIDENCE_VIEWERS = {"CUSTOMER", "AGENT", "CLAIMS_OFFICER", "SURVEYOR", "MANAGER"}

# Routes added by the digital claims upgrade. Each one lists exactly which
# roles may call it, so none of them inherits permissions granted to a whole
# resource in _ROLE_METHODS. Record scope (own claim, assigned inspection,
# own notification) is still checked afterwards by _ensure_record_scope, and
# finer rules (participant-only video tokens) live in the endpoints.
EXPLICIT_OPERATIONS: dict[str, set[str]] = {
    # Notifications and timeline
    "GET /notifications/": _ALL_ROLES,
    "GET /notifications/unread-count": _ALL_ROLES,
    "POST /notifications/{notification_id}/read": _ALL_ROLES,
    "POST /notifications/read-all": _ALL_ROLES,
    "GET /claims/{claim_id}/timeline": _CLAIM_READERS,
    # Evidence
    "POST /claims/{claim_id}/evidence/upload-url": {"CUSTOMER", "AGENT", "SURVEYOR"},
    "POST /claims/{claim_id}/evidence/{evidence_id}/confirm": {"CUSTOMER", "AGENT", "SURVEYOR"},
    "GET /claims/{claim_id}/evidence": _EVIDENCE_VIEWERS,
    "GET /claims/{claim_id}/evidence/{evidence_id}/url": _EVIDENCE_VIEWERS,
    "DELETE /claims/{claim_id}/evidence/{evidence_id}": {"CUSTOMER", "AGENT", "SURVEYOR"},
    # Evidence requests
    "POST /claims/{claim_id}/evidence-requests": {"CLAIMS_OFFICER", "SURVEYOR"},
    "GET /claims/{claim_id}/evidence-requests": _EVIDENCE_VIEWERS,
    "POST /evidence-requests/{request_id}/fulfil": {"CUSTOMER"},
    "POST /evidence-requests/{request_id}/cancel": {"CLAIMS_OFFICER", "SURVEYOR"},
    # Inspection workflow
    "POST /claims/{claim_id}/self-inspection": {"CUSTOMER", "AGENT"},
    "GET /inspections/{inspection_id}/checklist": _EVIDENCE_VIEWERS,
    "POST /inspections/{inspection_id}/submit": {"CUSTOMER", "AGENT"},
    "POST /claims/{claim_id}/remote-inspection-requests": {"CLAIMS_OFFICER"},
    "POST /inspections/{inspection_id}/assign": {"CLAIMS_OFFICER"},
    "GET /inspections/{inspection_id}/findings": {"CLAIMS_OFFICER", "SURVEYOR", "MANAGER"},
    "POST /inspections/{inspection_id}/findings": {"SURVEYOR"},
    "PATCH /inspections/{inspection_id}/findings/{finding_id}": {"SURVEYOR"},
    "DELETE /inspections/{inspection_id}/findings/{finding_id}": {"SURVEYOR"},
    "POST /inspections/{inspection_id}/report": {"SURVEYOR"},
    # Video inspections (tokens: participants only, never admins)
    "POST /inspections/{inspection_id}/video-sessions": {"CLAIMS_OFFICER", "SURVEYOR"},
    "GET /inspections/{inspection_id}/video-sessions": _EVIDENCE_VIEWERS,
    "POST /video-sessions/{session_id}/token": {"CUSTOMER", "SURVEYOR"},
    "POST /video-sessions/{session_id}/end": {"CLAIMS_OFFICER", "SURVEYOR"},
    "POST /video-sessions/{session_id}/cancel": {"CLAIMS_OFFICER", "SURVEYOR"},
}

# Operations even ADMIN may not perform: joining a customer's video call is
# limited to the people on it.
_ADMIN_EXCLUDED = {"POST /video-sessions/{session_id}/token"}


def _resource(route_path: str) -> str:
    return route_path.strip("/").split("/", 1)[0]


def _operation_allowed(role: str, method: str, route_path: str) -> bool:
    if role == "ADMIN":
        return f"{method} {route_path}" not in _ADMIN_EXCLUDED
    if route_path == "/auth/me" and method == "GET":
        return True
    operation = f"{method} {route_path}"
    if operation in EXPLICIT_OPERATIONS:
        return role in EXPLICIT_OPERATIONS[operation]
    if any(
        operation in operations
        for role_operations in _SPECIAL_OPERATIONS.values()
        for operations in role_operations.values()
    ):
        return any(
            operation in operations
            for operations in _SPECIAL_OPERATIONS.get(role, {}).values()
        )
    if method in _ROLE_METHODS.get(role, {}).get(_resource(route_path), set()):
        return True
    return False


def _customer_id_for_claim(db: Session, claim_id: int) -> int | None:
    from app.models.claim import Claim

    row = db.query(Claim.customer_id).filter(Claim.id == claim_id).first()
    return row[0] if row else None


def _customer_id_for_settlement(db: Session, settlement_id: int) -> int | None:
    from app.models.settlement import Settlement

    row = db.query(Settlement.claim_id).filter(
        Settlement.id == settlement_id
    ).first()
    return _customer_id_for_claim(db, row[0]) if row else None


def _customer_id_for_payment(db: Session, payment_id: int) -> int | None:
    from app.models.payment import Payment

    row = db.query(Payment.settlement_id).filter(
        Payment.id == payment_id
    ).first()
    return _customer_id_for_settlement(db, row[0]) if row else None


def _customer_id_for_inspection(db: Session, inspection_id: int) -> int | None:
    from app.models.inspection import Inspection

    row = db.query(Inspection.claim_id).filter(
        Inspection.id == inspection_id
    ).first()
    return _customer_id_for_claim(db, row[0]) if row else None


def _customer_id_for_assessment(db: Session, assessment_id: int) -> int | None:
    from app.models.damage_assessment import DamageAssessment

    row = db.query(DamageAssessment.claim_id).filter(
        DamageAssessment.id == assessment_id
    ).first()
    return _customer_id_for_claim(db, row[0]) if row else None


def _surveyor_assigned_to_claim(db: Session, surveyor_id: int | None, claim_id: int) -> bool:
    from app.models.inspection import Inspection

    if surveyor_id is None:
        return False
    return (
        db.query(Inspection.id)
        .filter(Inspection.claim_id == claim_id, Inspection.surveyor_id == surveyor_id)
        .first()
        is not None
    )


def _claim_in_scope(db: Session, user: User, claim_id: int) -> bool:
    """Whether a claim is visible to the user under customer/surveyor scoping."""
    if user.role == "CUSTOMER":
        return user.customer_id is not None and _customer_id_for_claim(db, claim_id) == user.customer_id
    if user.role == "SURVEYOR":
        return _surveyor_assigned_to_claim(db, user.surveyor_id, claim_id)
    return True


def _ensure_record_scope(
    request: Request, db: Session, user: User, route_path: str
) -> None:
    from app.models.accident import Accident
    from app.models.customer import Customer
    from app.models.inspection import Inspection
    from app.models.policy import Policy
    from app.models.vehicle import Vehicle

    params = request.path_params
    customer_id = user.customer_id
    if "notification_id" in params:
        from app.models.notification import Notification

        notification = db.get(Notification, int(params["notification_id"]))
        if notification is None or notification.user_id != user.id:
            raise HTTPException(status_code=404, detail="Notification not found")
    if "evidence_id" in params:
        from app.models.claim_evidence import ClaimEvidence

        evidence = db.get(ClaimEvidence, int(params["evidence_id"]))
        if evidence is None or str(evidence.claim_id) != str(params.get("claim_id")):
            raise HTTPException(status_code=404, detail="Evidence not found")
    if "finding_id" in params:
        from app.models.inspection_finding import InspectionFinding

        finding = db.get(InspectionFinding, int(params["finding_id"]))
        if finding is None or str(finding.inspection_id) != str(params.get("inspection_id")):
            raise HTTPException(status_code=404, detail="Finding not found")
    if "session_id" in params:
        from app.models.inspection import Inspection as InspectionModel
        from app.models.video_session import VideoSession

        session = db.get(VideoSession, int(params["session_id"]))
        inspection = (
            db.get(InspectionModel, session.inspection_id) if session is not None else None
        )
        in_scope = inspection is not None and (
            inspection.surveyor_id == user.surveyor_id
            if user.role == "SURVEYOR"
            else _claim_in_scope(db, user, inspection.claim_id)
        )
        if not in_scope:
            raise HTTPException(status_code=404, detail="Video session not found")
    if "request_id" in params:
        from app.models.evidence_request import EvidenceRequest

        evidence_request = db.get(EvidenceRequest, int(params["request_id"]))
        if evidence_request is None or not _claim_in_scope(
            db, user, evidence_request.claim_id
        ):
            raise HTTPException(status_code=404, detail="Evidence request not found")
    if user.role == "CUSTOMER":
        if customer_id is None:
            raise HTTPException(status_code=403, detail="Customer account is not linked")
        if "customer_id" in params:
            record = db.get(Customer, int(params["customer_id"]))
            if record is None or record.id != customer_id:
                raise HTTPException(status_code=404, detail="Customer not found")
        if "vehicle_id" in params:
            record = db.get(Vehicle, int(params["vehicle_id"]))
            if record is None or record.customer_id != customer_id:
                raise HTTPException(status_code=404, detail="Vehicle not found")
        if "policy_id" in params:
            record = db.get(Policy, int(params["policy_id"]))
            if record is None or record.customer_id != customer_id:
                raise HTTPException(status_code=404, detail="Policy not found")
        if "accident_id" in params:
            record = db.get(Accident, int(params["accident_id"]))
            if record is None or record.customer_id != customer_id:
                raise HTTPException(status_code=404, detail="Accident not found")
        if "claim_id" in params:
            if _customer_id_for_claim(db, int(params["claim_id"])) != customer_id:
                raise HTTPException(status_code=404, detail="Claim not found")
        if "inspection_id" in params:
            if _customer_id_for_inspection(
                db, int(params["inspection_id"])
            ) != customer_id:
                raise HTTPException(status_code=404, detail="Inspection not found")
        if "assessment_id" in params:
            if _customer_id_for_assessment(
                db, int(params["assessment_id"])
            ) != customer_id:
                raise HTTPException(status_code=404, detail="Assessment not found")
        if "settlement_id" in params:
            if _customer_id_for_settlement(
                db, int(params["settlement_id"])
            ) != customer_id:
                raise HTTPException(status_code=404, detail="Settlement not found")
        if "payment_id" in params:
            if _customer_id_for_payment(
                db, int(params["payment_id"])
            ) != customer_id:
                raise HTTPException(status_code=404, detail="Payment not found")
        if route_path == "/payments/settlement/{settlement_id}":
            settlement_id = int(params["settlement_id"])
            if _customer_id_for_settlement(db, settlement_id) != customer_id:
                raise HTTPException(status_code=404, detail="Settlement not found")
    elif user.role == "SURVEYOR":
        surveyor_id = user.surveyor_id
        if surveyor_id is None:
            raise HTTPException(
                status_code=403,
                detail="Surveyor account is not linked to a surveyor record",
            )
        if "inspection_id" in params:
            inspection = db.get(Inspection, int(params["inspection_id"]))
            if inspection is None or inspection.surveyor_id != surveyor_id:
                raise HTTPException(status_code=404, detail="Inspection not found")
        if "claim_id" in params and route_path.startswith(
            ("/claims/", "/inspections/claim/", "/damage-assessments/claim/")
        ):
            from app.models.inspection import Inspection as InspectionModel

            assigned = (
                db.query(InspectionModel.id)
                .filter(
                    InspectionModel.claim_id == int(params["claim_id"]),
                    InspectionModel.surveyor_id == surveyor_id,
                )
                .first()
            )
            if assigned is None:
                raise HTTPException(status_code=404, detail="Assigned claim not found")
        if "assessment_id" in params:
            from app.models.damage_assessment import DamageAssessment
            from app.models.inspection import Inspection as InspectionModel

            assessment = db.get(
                DamageAssessment, int(params["assessment_id"])
            )
            assigned = assessment is not None and (
                db.query(InspectionModel.id)
                .filter(
                    InspectionModel.claim_id == assessment.claim_id,
                    InspectionModel.surveyor_id == surveyor_id,
                )
                .first()
                is not None
            )
            if not assigned:
                raise HTTPException(status_code=404, detail="Assessment not found")


async def authorize_request(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    claims = decode_access_token(credentials.credentials)
    try:
        user_id = int(claims["sub"]) if claims else 0
    except (KeyError, TypeError, ValueError):
        user_id = 0
    user = db.get(User, user_id) if user_id > 0 else None
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive account",
            headers={"WWW-Authenticate": "Bearer"},
        )

    route_path = request.scope["route"].path
    # Vercel deployments mount every router under /api; permissions are
    # written against the unprefixed paths.
    if route_path.startswith("/api/"):
        route_path = route_path[len("/api"):]
    if not _operation_allowed(user.role, request.method, route_path):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your role is not permitted to perform this action",
        )

    _ensure_record_scope(request, db, user, route_path)
    request.state.user = user
    return user


def require_admin() -> Callable:
    async def admin_only(user: User = Depends(authorize_request)) -> User:
        if user.role != "ADMIN":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator access required",
            )
        return user

    return admin_only
