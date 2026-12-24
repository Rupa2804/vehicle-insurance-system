import type { ClaimEvent } from "../types";
import { formatDateTime, sentenceCase, titleCase } from "./common";

const LABELS: Record<string, string> = {
  MIGRATED: "Claim history starts",
  CLAIM_SUBMITTED: "Claim submitted",
  CLAIM_UPDATED: "Claim details updated",
  CLAIM_STATUS_CHANGED: "Status changed",
  CLAIM_APPROVED: "Claim approved",
  CLAIM_REJECTED: "Claim rejected",
  EVIDENCE_UPLOADED: "Evidence added",
  EVIDENCE_DELETED: "Evidence removed",
  EVIDENCE_REQUESTED: "More evidence requested",
  EVIDENCE_REQUEST_CLOSED: "Evidence request closed",
  SELF_INSPECTION_STARTED: "Self-inspection started",
  SELF_INSPECTION_SUBMITTED: "Self-inspection submitted",
  REMOTE_INSPECTION_REQUESTED: "Video inspection requested",
  INSPECTION_SCHEDULED: "Inspection scheduled",
  INSPECTION_ASSIGNED: "Surveyor assigned",
  INSPECTION_STATUS_CHANGED: "Inspection updated",
  INSPECTION_COMPLETED: "Inspection completed",
  INSPECTION_REFERRED: "Referred for physical inspection",
  VIDEO_SESSION_SCHEDULED: "Video call scheduled",
  VIDEO_SESSION_ENDED: "Video call ended",
  VIDEO_SESSION_CANCELLED: "Video call cancelled",
  ASSESSMENT_CREATED: "Damage assessment added",
  ASSESSMENT_APPROVED: "Damage assessment approved",
  SETTLEMENT_INITIATED: "Settlement started",
  SETTLEMENT_UPDATED: "Settlement updated",
  PAYMENT_COMPLETED: "Payment completed",
  PAYMENT_FAILED: "Payment failed",
  PAYMENT_REFUNDED: "Payment refunded",
};

function describe(event: ClaimEvent): string | null {
  const details = event.details ?? {};
  if (typeof details.reason === "string" && details.reason) return `Reason: ${details.reason}`;
  if (typeof details.message === "string" && details.message) return String(details.message);
  if (event.from_status && event.to_status) {
    return `${sentenceCase(event.from_status)} → ${sentenceCase(event.to_status)}`;
  }
  if (event.to_status && event.event_type !== "CLAIM_SUBMITTED") return `Now ${sentenceCase(event.to_status).toLowerCase()}`;
  return null;
}

export function Timeline({ events }: { events: ClaimEvent[] }) {
  if (!events.length) return <p className="muted-text">No activity recorded yet.</p>;
  return (
    <ol className="timeline">
      {events.map((event) => {
        const extra = describe(event);
        return (
          <li key={event.id} className={event.internal ? "timeline-internal" : ""}>
            <span className="timeline-dot" aria-hidden="true" />
            <div>
              <strong>{LABELS[event.event_type] ?? titleCase(event.event_type)}</strong>
              {extra && <span className="timeline-extra">{extra}</span>}
              <span className="timeline-meta">
                {formatDateTime(event.created_at)}
                {event.actor_role ? ` · ${titleCase(event.actor_role)}` : ""}
                {event.internal ? " · Internal" : ""}
              </span>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
