"""Surveyor findings and the inspection report.

A report never approves anything. It turns the surveyor's findings into
draft damage assessments (approved_cost empty) that a claims officer reviews
and approves through the existing assessment endpoints.
"""

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.claim_evidence import ClaimEvidence
from app.models.damage_assessment import DamageAssessment
from app.models.inspection import Inspection
from app.models.inspection_finding import InspectionFinding
from app.models.user import User
from app.services.event_service import OFFICERS, EventService
from app.services.inspection_service import InspectionService
from app.utils.exceptions import ConflictError, NotFoundError, ValidationError

# Inspection statuses in which a surveyor can record findings and report.
_WORKING_STATUSES = {"SCHEDULED", "IN_PROGRESS", "SUBMITTED"}


class InspectionReportService:

    def __init__(self, db: Session):
        self.db = db
        self.inspections = InspectionService(db)

    def _working_inspection(self, inspection_id: int) -> Inspection:
        inspection = self.inspections.get_inspection(inspection_id)
        if inspection.surveyor_id is None:
            raise ConflictError("Assign a surveyor before recording findings")
        if inspection.status not in _WORKING_STATUSES:
            raise ConflictError(f"The inspection is {inspection.status.lower()}")
        return inspection

    def _check_evidence(self, inspection: Inspection, evidence_id: int | None) -> None:
        if evidence_id is None:
            return
        evidence = self.db.get(ClaimEvidence, evidence_id)
        if (
            evidence is None
            or evidence.claim_id != inspection.claim_id
            or evidence.status != "UPLOADED"
        ):
            raise NotFoundError("Evidence not found")

    def _finding(self, inspection_id: int, finding_id: int) -> InspectionFinding:
        finding = self.db.get(InspectionFinding, finding_id)
        if finding is None or finding.inspection_id != inspection_id:
            raise NotFoundError("Finding not found")
        return finding

    # Findings ----------------------------------------------------------------

    def list_findings(self, inspection_id: int) -> list[InspectionFinding]:
        self.inspections.get_inspection(inspection_id)
        return (
            self.db.query(InspectionFinding)
            .filter(InspectionFinding.inspection_id == inspection_id)
            .order_by(InspectionFinding.id)
            .all()
        )

    def add_finding(self, inspection_id: int, data) -> InspectionFinding:
        inspection = self._working_inspection(inspection_id)
        self._check_evidence(inspection, data.evidence_id)
        finding = InspectionFinding(inspection_id=inspection_id, **data.model_dump())
        self.db.add(finding)
        if inspection.status == "SCHEDULED":
            inspection.status = "IN_PROGRESS"
        self.db.commit()
        self.db.refresh(finding)
        return finding

    def update_finding(self, inspection_id: int, finding_id: int, data) -> InspectionFinding:
        inspection = self._working_inspection(inspection_id)
        finding = self._finding(inspection_id, finding_id)
        changes = data.model_dump(exclude_unset=True)
        if "evidence_id" in changes:
            self._check_evidence(inspection, changes["evidence_id"])
        for key, value in changes.items():
            if value is None and key not in {"notes", "evidence_id"}:
                continue
            setattr(finding, key, value)
        self.db.commit()
        self.db.refresh(finding)
        return finding

    def delete_finding(self, inspection_id: int, finding_id: int) -> dict:
        self._working_inspection(inspection_id)
        finding = self._finding(inspection_id, finding_id)
        self.db.delete(finding)
        self.db.commit()
        return {"message": "Finding deleted"}

    # Report ------------------------------------------------------------------

    def submit_report(self, inspection_id: int, data, actor: User) -> Inspection:
        inspection = self._working_inspection(inspection_id)
        findings = self.list_findings(inspection_id)
        if data.recommendation != "PHYSICAL_REQUIRED" and not findings:
            raise ValidationError("Record at least one finding before reporting")

        total = sum((finding.estimated_cost for finding in findings), Decimal("0"))
        for finding in findings:
            remarks = finding.repair_action
            if finding.notes:
                remarks = f"{remarks}: {finding.notes}"
            self.db.add(
                DamageAssessment(
                    claim_id=inspection.claim_id,
                    inspection_id=inspection.id,
                    component=finding.component,
                    damage_type=finding.damage_type,
                    severity=finding.severity,
                    estimated_cost=finding.estimated_cost,
                    approved_cost=None,
                    remarks=remarks,
                    created_by_user_id=actor.id,
                )
            )

        previous_status = inspection.status
        inspection.findings_summary = data.findings_summary
        inspection.recommendation = data.recommendation
        if data.vehicle_condition is not None:
            inspection.vehicle_condition = data.vehicle_condition
        if findings:
            inspection.estimated_cost = total
        referred = data.recommendation == "PHYSICAL_REQUIRED"
        inspection.status = "REFERRED" if referred else "COMPLETED"
        if not referred:
            inspection.completed_at = datetime.now(timezone.utc)
        self.inspections.release(
            self.inspections.surveyor_repository.get_by_id(inspection.surveyor_id)
        )

        follow_up = None
        if referred:
            follow_up = Inspection(
                claim_id=inspection.claim_id,
                surveyor_id=None,
                inspection_type="PHYSICAL",
                inspection_date=datetime.now(timezone.utc),
                remarks=f"Referred from inspection {inspection.id}",
                status="REQUESTED",
            )
            self.db.add(follow_up)
        self.db.flush()

        self.inspections.record_changes(
            inspection, previous_status, inspection.surveyor_id, actor
        )
        if findings:
            EventService(self.db).record(
                inspection.claim_id,
                "ASSESSMENT_CREATED",
                actor,
                details={
                    "inspection_id": inspection.id,
                    "assessments": len(findings),
                    "estimated_total": total,
                },
                notify=[OFFICERS],
            )
        if follow_up is not None:
            EventService(self.db).record(
                inspection.claim_id,
                "INSPECTION_STATUS_CHANGED",
                actor,
                to_status="REQUESTED",
                details={"inspection_id": follow_up.id, "inspection_type": "PHYSICAL"},
                internal=True,
                notify=[OFFICERS],
            )
        self.inspections.sync_claim_status(inspection.claim_id, actor)
        self.db.commit()
        self.db.refresh(inspection)
        return inspection
