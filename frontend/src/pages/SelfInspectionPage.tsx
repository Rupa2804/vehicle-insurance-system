import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CheckCircle2, Circle, Send } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getChecklist, getInspection, submitSelfInspection } from "../api/claims";
import { readableError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { Loading, Notice, StatusBadge, titleCase } from "../components/common";
import { EvidenceUploader } from "../components/EvidenceUploader";
import type { EvidenceAngle } from "../types";

const HINTS: Record<string, string> = {
  FRONT: "Stand about 3 metres away so the whole front is in view.",
  REAR: "Include the number plate.",
  LEFT: "Capture the full side, wheel to wheel.",
  RIGHT: "Capture the full side, wheel to wheel.",
  ODOMETER: "Turn the ignition on so the reading is visible.",
  CLOSE_UP: "Get close to the main damage in good light.",
  INTERIOR: "Optional: any damage inside the vehicle.",
};

export function SelfInspectionPage() {
  const inspectionId = Number(useParams().inspectionId);
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const inspection = useQuery({ queryKey: ["inspection", inspectionId], queryFn: () => getInspection(inspectionId) });
  const checklist = useQuery({ queryKey: ["inspection", inspectionId, "checklist"], queryFn: () => getChecklist(inspectionId) });
  const submit = useMutation({
    mutationFn: () => submitSelfInspection(inspectionId),
    onSuccess: () => {
      setError("");
      setMessage("Submitted. A surveyor will review your photos — this does not approve the claim by itself.");
      void queryClient.invalidateQueries({ queryKey: ["inspection", inspectionId] });
    },
    onError: (problem) => setError(readableError(problem)),
  });

  if (inspection.isLoading || checklist.isLoading) return <Loading label="Loading checklist…" />;
  if (inspection.isError || !inspection.data) return <Notice kind="error">{readableError(inspection.error)}</Notice>;
  if (checklist.isError || !checklist.data) return <Notice kind="error">{readableError(checklist.error)}</Notice>;

  const data = inspection.data;
  const items = checklist.data.items;
  const required = items.filter((item) => item.required);
  const done = required.filter((item) => item.done).length;
  const editable = data.status === "IN_PROGRESS" && (user?.role === "CUSTOMER" || user?.role === "AGENT");
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["inspection", inspectionId] });
  const extras: EvidenceAngle[] = ["INTERIOR", "OTHER"];

  return (
    <div className="page-stack narrow-page">
      <Link className="back-link" to={`/claims/${data.claim_id}`}><ArrowLeft size={15} /> Back to claim</Link>
      <section className="welcome-row">
        <div>
          <h1>Photograph your vehicle</h1>
          <p className="page-subtitle">
            Take each photo below. On a phone, the button opens your camera. Photos go straight to secure storage
            and only the claim team can see them.
          </p>
        </div>
        <StatusBadge status={data.status} />
      </section>
      {message && <Notice kind="success">{message}</Notice>}
      {error && <Notice kind="error" onClose={() => setError("")}>{error}</Notice>}

      <div className="progress-line" aria-label={`${done} of ${required.length} required photos done`}>
        <div style={{ width: `${(done / Math.max(required.length, 1)) * 100}%` }} />
      </div>
      <p className="muted-text">{done} of {required.length} required photos done</p>

      <ul className="checklist">
        {required.map((item) => (
          <li key={item.angle} className={item.done ? "checklist-done" : ""}>
            {item.done ? <CheckCircle2 size={20} /> : <Circle size={20} />}
            <div className="checklist-copy">
              <strong>{titleCase(item.angle)}</strong>
              <span>{HINTS[item.angle] ?? ""}</span>
              {item.evidence_ids.length > 1 && <span>{item.evidence_ids.length} photos</span>}
            </div>
            {editable && (
              <EvidenceUploader
                compact
                capture
                photosOnly
                claimId={data.claim_id}
                inspectionId={inspectionId}
                angle={item.angle}
                label={item.done ? "Retake" : "Take photo"}
                onUploaded={refresh}
              />
            )}
          </li>
        ))}
      </ul>

      {editable && (
        <div className="checklist-extra">
          <span className="muted-text">Anything else worth showing?</span>
          {extras.map((angle) => (
            <EvidenceUploader key={angle} compact photosOnly claimId={data.claim_id} inspectionId={inspectionId}
              angle={angle} label={`Add ${titleCase(angle).toLowerCase()} photo`} onUploaded={refresh} />
          ))}
        </div>
      )}

      {editable ? (
        <button className="button button-primary submit-wide" type="button"
          disabled={!checklist.data.complete || submit.isPending} onClick={() => submit.mutate()}>
          <Send size={15} /> Submit for review
        </button>
      ) : data.status !== "IN_PROGRESS" ? (
        <Notice kind="info">
          This self-inspection is {titleCase(data.status).toLowerCase()}. A surveyor reviews it before any decision on the claim.
        </Notice>
      ) : null}
    </div>
  );
}
