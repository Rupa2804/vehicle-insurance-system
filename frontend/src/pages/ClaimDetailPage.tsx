import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  Camera,
  CheckCircle2,
  Circle,
  ClipboardCheck,
  Video,
} from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  approveAssessment,
  assignInspection,
  cancelEvidenceRequest,
  cancelInspection,
  createEvidenceRequest,
  fulfilEvidenceRequest,
  getClaim,
  getClaimAssessments,
  getClaimInspections,
  getTimeline,
  listEvidence,
  listEvidenceRequests,
  listSurveyors,
  requestRemoteInspection,
  setClaimStatus,
  startSelfInspection,
} from "../api/claims";
import { readableError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import {
  EmptyState,
  formatDate,
  formatDateTime,
  localInputToIso,
  Loading,
  money,
  Notice,
  Panel,
  StatusBadge,
  titleCase,
} from "../components/common";
import { EvidenceGallery } from "../components/EvidenceGallery";
import { EvidenceUploader } from "../components/EvidenceUploader";
import { Timeline } from "../components/Timeline";
import type {
  Assessment,
  Claim,
  EvidenceAngle,
  EvidenceRequest,
  Inspection,
  Role,
  User,
} from "../types";

const ANGLES: EvidenceAngle[] = ["FRONT", "REAR", "LEFT", "RIGHT", "CLOSE_UP", "INTERIOR", "ODOMETER", "OTHER"];
const OPEN_CLAIM = ["SUBMITTED", "UNDER_REVIEW", "INSPECTION_PENDING", "INFO_REQUESTED"];
const ACTIVE_INSPECTION = ["REQUESTED", "SCHEDULED", "IN_PROGRESS", "SUBMITTED"];

function can(user: User | null, roles: Role[]): boolean {
  return Boolean(user && (user.role === "ADMIN" || roles.includes(user.role)));
}

/** A plain-language "what happens next" line for the signed-in person. */
function nextStep(claim: Claim, role: Role, inspections: Inspection[], openRequests: number): string {
  const selfOpen = inspections.find((item) => item.inspection_type === "SELF" && item.status === "IN_PROGRESS");
  if (role === "CUSTOMER") {
    if (openRequests) return "We need a little more from you. Add the requested photos or documents below.";
    if (selfOpen) return "Finish your self-inspection photos so a surveyor can review them.";
    if (claim.status === "INSPECTION_PENDING") return "An inspection is in progress. We'll notify you about any call or visit.";
    if (claim.status === "APPROVED") return "Your claim is approved. Settlement and payment come next.";
    if (claim.status === "SETTLED") return "Your claim has been paid.";
    if (claim.status === "REJECTED") return "Your claim was rejected. See the timeline for the reason.";
    return "We're reviewing your claim. You can add photos now to speed things up.";
  }
  if (role === "CLAIMS_OFFICER" || role === "ADMIN") {
    if (claim.status === "SUBMITTED") return "Start the review, then arrange an inspection.";
    if (claim.status === "INFO_REQUESTED") return "Waiting for the customer to add the requested evidence.";
    if (claim.status === "INSPECTION_PENDING") return "Waiting for the inspection to finish. Assign a surveyor if one is needed.";
    if (claim.status === "UNDER_REVIEW") return "Approve once a surveyor has completed an inspection and you have approved an assessment, or reject with a reason.";
  }
  if (role === "SURVEYOR") return "Review the evidence, record findings and submit your report from the inspection page.";
  return `This claim is ${titleCase(claim.status).toLowerCase()}.`;
}

export function ClaimDetailPage() {
  const claimId = Number(useParams().claimId);
  const { user } = useAuth();
  const role = user?.role ?? "CUSTOMER";
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const seesEvidence = can(user, ["CUSTOMER", "AGENT", "CLAIMS_OFFICER", "SURVEYOR", "MANAGER"]);
  const seesInspections = can(user, ["CUSTOMER", "CLAIMS_OFFICER", "SURVEYOR", "FINANCE", "MANAGER"]);
  const seesAssessments = can(user, ["CUSTOMER", "CLAIMS_OFFICER", "SURVEYOR", "MANAGER"]);
  const isOfficer = can(user, ["CLAIMS_OFFICER"]);
  const isCustomerSide = role === "CUSTOMER" || role === "AGENT";
  const canUpload = can(user, ["CUSTOMER", "AGENT", "SURVEYOR"]) && role !== "ADMIN";

  const claim = useQuery({ queryKey: ["claim", claimId, "summary"], queryFn: () => getClaim(claimId) });
  const inspections = useQuery({
    queryKey: ["claim", claimId, "inspections"],
    queryFn: () => getClaimInspections(claimId),
    enabled: seesInspections && claim.isSuccess,
  });
  const evidence = useQuery({
    queryKey: ["claim", claimId, "evidence"],
    queryFn: () => listEvidence(claimId),
    enabled: seesEvidence && claim.isSuccess,
  });
  const requests = useQuery({
    queryKey: ["claim", claimId, "requests"],
    queryFn: () => listEvidenceRequests(claimId),
    enabled: seesEvidence && claim.isSuccess,
  });
  const assessments = useQuery({
    queryKey: ["claim", claimId, "assessments"],
    queryFn: () => getClaimAssessments(claimId),
    enabled: seesAssessments && claim.isSuccess,
  });
  const timeline = useQuery({
    queryKey: ["claim", claimId, "timeline"],
    queryFn: () => getTimeline(claimId),
    enabled: claim.isSuccess,
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["claim", claimId] });
    void queryClient.invalidateQueries({ queryKey: ["resource"] });
  };
  const report = (message: string) => {
    setError("");
    setNotice(message);
    refresh();
  };
  const fail = (problem: unknown) => {
    setNotice("");
    setError(readableError(problem));
  };

  const selfInspection = useMutation({
    mutationFn: () => startSelfInspection(claimId),
    onSuccess: (inspection) => navigate(`/inspections/${inspection.id}/self`),
    onError: fail,
  });

  if (!Number.isInteger(claimId) || claimId < 1) return <Notice kind="error">This claim link is not valid.</Notice>;
  if (claim.isLoading) return <Loading label="Loading claim…" />;
  if (claim.isError || !claim.data) {
    return (
      <div className="page-stack">
        <Link className="back-link" to="/claims"><ArrowLeft size={15} /> All claims</Link>
        <Notice kind="error">{readableError(claim.error)}</Notice>
      </div>
    );
  }

  const data = claim.data;
  const inspectionList = inspections.data ?? [];
  const requestList = requests.data ?? [];
  const openRequests = requestList.filter((item) => item.status === "OPEN");
  const claimOpen = OPEN_CLAIM.includes(data.status);
  const activeSelf = inspectionList.find(
    (item) => item.inspection_type === "SELF" && ACTIVE_INSPECTION.includes(item.status),
  );

  return (
    <div className="page-stack claim-detail">
      <Link className="back-link" to="/claims"><ArrowLeft size={15} /> All claims</Link>
      <section className="welcome-row">
        <div>
          <div className="case-ref">{data.claim_number}</div>
          <h1>{titleCase(data.claim_type)} claim</h1>
          <p className="page-subtitle">{nextStep(data, role, inspectionList, openRequests.length)}</p>
        </div>
        <StatusBadge status={data.status} />
      </section>

      {notice && <Notice kind="success" onClose={() => setNotice("")}>{notice}</Notice>}
      {error && <Notice kind="error" onClose={() => setError("")}>{error}</Notice>}

      <section className="summary-grid" aria-label="Claim summary">
        <div><span>Claimed amount</span><strong>{money(data.claimed_amount)}</strong></div>
        <div><span>Priority</span><strong>{titleCase(data.priority)}</strong></div>
        <div><span>Filed</span><strong>{formatDate(data.created_at)}</strong></div>
        <div><span>Policy · Vehicle · Accident</span><strong>#{data.policy_id} · #{data.vehicle_id} · #{data.accident_id}</strong></div>
      </section>
      {data.description && <p className="claim-description">{data.description}</p>}

      {isOfficer && (
        <OfficerDecision
          claim={data}
          inspections={inspectionList}
          assessments={assessments.data ?? []}
          onDone={report}
          onError={fail}
        />
      )}

      <div className={`detail-columns ${role === "CUSTOMER" && openRequests.length ? "requests-first" : ""}`}>
        <div className="detail-main">
          {seesInspections && (
            <Panel
              title="Inspections"
              subtitle="Self, video and physical inspections for this claim"
              actions={
                isCustomerSide && claimOpen && (
                  activeSelf ? (
                    <Link className="button button-primary" to={`/inspections/${activeSelf.id}/self`}>
                      <Camera size={15} /> {activeSelf.status === "IN_PROGRESS" ? "Continue self-inspection" : "View self-inspection"}
                    </Link>
                  ) : role === "CUSTOMER" ? (
                    <button
                      className="button button-primary"
                      type="button"
                      disabled={selfInspection.isPending}
                      onClick={() => selfInspection.mutate()}
                    >
                      <Camera size={15} /> Start self-inspection
                    </button>
                  ) : null
                )
              }
            >
              {inspections.isLoading ? <Loading /> : (
                <InspectionList
                  inspections={inspectionList}
                  role={role}
                  surveyorId={user?.surveyor_id ?? null}
                  isOfficer={isOfficer}
                  onDone={report}
                  onError={fail}
                />
              )}
              {isOfficer && claimOpen && !inspectionList.some(
                (item) => item.inspection_type === "REMOTE" && ACTIVE_INSPECTION.includes(item.status),
              ) && (
                <RemoteInspectionForm claimId={claimId} onDone={report} onError={fail} />
              )}
            </Panel>
          )}

          {seesEvidence && (
            <Panel
              title="Evidence"
              subtitle="Photos, videos and documents. Files are private and open with a short-lived link."
              actions={canUpload && claimOpen && (
                <EvidenceUploader claimId={claimId} onUploaded={() => report("File uploaded.")} />
              )}
            >
              {evidence.isLoading ? <Loading /> : evidence.isError ? (
                <Notice kind="error">{readableError(evidence.error)}</Notice>
              ) : (
                <EvidenceGallery claimId={claimId} evidence={evidence.data ?? []} currentUserId={user?.id} />
              )}
            </Panel>
          )}

          {seesAssessments && (
            <Panel title="Damage assessments" subtitle="Draft assessments come from surveyor reports and need an officer's approval">
              <AssessmentList
                assessments={assessments.data ?? []}
                canApprove={isOfficer}
                onDone={report}
                onError={fail}
              />
            </Panel>
          )}
        </div>

        <aside className="detail-side">
          {seesEvidence && (
            <Panel title="Evidence requests" subtitle={openRequests.length ? `${openRequests.length} open` : "Nothing outstanding"}>
              <RequestList
                claimId={claimId}
                requests={requestList}
                role={role}
                canAnswer={role === "CUSTOMER"}
                canCancel={can(user, ["CLAIMS_OFFICER", "SURVEYOR"])}
                onDone={report}
                onError={fail}
              />
              {can(user, ["CLAIMS_OFFICER", "SURVEYOR"]) && claimOpen && (
                <EvidenceRequestForm claimId={claimId} onDone={report} onError={fail} />
              )}
            </Panel>
          )}
          <Panel title="Timeline" subtitle={role === "CUSTOMER" ? "Updates on your claim" : "Full audit history"}>
            {timeline.isLoading ? <Loading /> : <Timeline events={timeline.data ?? []} />}
          </Panel>
        </aside>
      </div>
    </div>
  );
}

// Officer decision ------------------------------------------------------------

function OfficerDecision({
  claim,
  inspections,
  assessments,
  onDone,
  onError,
}: {
  claim: Claim;
  inspections: Inspection[];
  assessments: Assessment[];
  onDone: (message: string) => void;
  onError: (problem: unknown) => void;
}) {
  const [reason, setReason] = useState("");
  const [rejecting, setRejecting] = useState(false);
  const status = useMutation({
    mutationFn: ({ next, why }: { next: "UNDER_REVIEW" | "APPROVED" | "REJECTED"; why?: string }) =>
      setClaimStatus(claim.id, next, why),
    onSuccess: (updated) => {
      setRejecting(false);
      setReason("");
      onDone(`Claim is now ${titleCase(updated.status).toLowerCase()}.`);
    },
    onError,
  });
  const inspected = inspections.some((item) => item.status === "COMPLETED" && item.surveyor_id !== null);
  const assessed = assessments.some((item) => item.approved_cost !== null);

  if (!["SUBMITTED", "UNDER_REVIEW", "INSPECTION_PENDING", "INFO_REQUESTED"].includes(claim.status)) return null;
  return (
    <section className="panel decision-panel" aria-label="Claim decision">
      <div className="decision-copy">
        <h2>Decision</h2>
        <ul className="readiness">
          <li className={inspected ? "ready" : ""}>
            {inspected ? <CheckCircle2 size={15} /> : <Circle size={15} />} Surveyor completed an inspection
          </li>
          <li className={assessed ? "ready" : ""}>
            {assessed ? <CheckCircle2 size={15} /> : <Circle size={15} />} At least one assessment approved
          </li>
        </ul>
        <p className="muted-text">A customer self-inspection alone is never enough to approve a claim.</p>
      </div>
      <div className="decision-actions">
        {claim.status === "SUBMITTED" && (
          <button className="button button-primary" type="button" disabled={status.isPending}
            onClick={() => status.mutate({ next: "UNDER_REVIEW" })}>
            Start review
          </button>
        )}
        {claim.status === "UNDER_REVIEW" && !rejecting && (
          <>
            <button className="button button-primary" type="button"
              disabled={status.isPending || !inspected || !assessed}
              title={!inspected || !assessed ? "Complete the checks on the left first" : undefined}
              onClick={() => status.mutate({ next: "APPROVED" })}>
              Approve claim
            </button>
            <button className="button button-secondary" type="button" onClick={() => setRejecting(true)}>
              Reject…
            </button>
          </>
        )}
        {claim.status !== "SUBMITTED" && claim.status !== "UNDER_REVIEW" && (
          <span className="muted-text">Decisions open again when the claim returns to review.</span>
        )}
        {rejecting && (
          <form
            className="reject-form"
            onSubmit={(event) => {
              event.preventDefault();
              status.mutate({ next: "REJECTED", why: reason.trim() });
            }}
          >
            <label className="form-field">
              <span>Reason the customer will see <em>*</em></span>
              <textarea required minLength={3} maxLength={1000} value={reason}
                onChange={(event) => setReason(event.target.value)} rows={3} />
            </label>
            <div className="inline-actions">
              <button className="button button-secondary" type="button" onClick={() => setRejecting(false)}>Cancel</button>
              <button className="button button-primary" type="submit" disabled={status.isPending || reason.trim().length < 3}>
                Reject claim
              </button>
            </div>
          </form>
        )}
      </div>
    </section>
  );
}

// Inspections -----------------------------------------------------------------

function InspectionList({
  inspections,
  role,
  surveyorId,
  isOfficer,
  onDone,
  onError,
}: {
  inspections: Inspection[];
  role: Role;
  surveyorId: number | null;
  isOfficer: boolean;
  onDone: (message: string) => void;
  onError: (problem: unknown) => void;
}) {
  const [assigning, setAssigning] = useState<number | null>(null);
  const cancel = useMutation({
    mutationFn: cancelInspection,
    onSuccess: () => onDone("Inspection cancelled."),
    onError,
  });
  if (!inspections.length) {
    return <EmptyState title="No inspections yet" description="Inspections appear here once one is started or requested." />;
  }
  return (
    <ul className="inspection-list">
      {inspections.map((item) => {
        const active = ACTIVE_INSPECTION.includes(item.status);
        const mine = role === "SURVEYOR" && item.surveyor_id === surveyorId;
        const assignable = isOfficer && active && (item.inspection_type !== "SELF" || item.status === "SUBMITTED");
        return (
          <li key={item.id}>
            <div className="inspection-row">
              <span className="inspection-type">
                {item.inspection_type === "REMOTE" ? <Video size={16} /> : item.inspection_type === "SELF" ? <Camera size={16} /> : <ClipboardCheck size={16} />}
              </span>
              <div className="inspection-copy">
                <strong>{item.inspection_type === "REMOTE" ? "Video inspection" : item.inspection_type === "SELF" ? "Self-inspection" : "Physical inspection"}</strong>
                <span>
                  {item.scheduled_start ? `Scheduled ${formatDateTime(item.scheduled_start)}` : formatDate(item.inspection_date)}
                  {item.surveyor_id ? ` · Surveyor #${item.surveyor_id}` : " · No surveyor yet"}
                  {item.recommendation ? ` · ${titleCase(item.recommendation)}` : ""}
                </span>
              </div>
              <StatusBadge status={item.status} />
              <div className="inline-actions">
                {(mine || (isOfficer && item.inspection_type !== "SELF")) && (
                  <Link className="button button-table" to={`/inspections/${item.id}`}>Open</Link>
                )}
                {role === "CUSTOMER" && item.inspection_type === "SELF" && (
                  <Link className="button button-table" to={`/inspections/${item.id}/self`}>Photos</Link>
                )}
                {role === "CUSTOMER" && item.inspection_type === "REMOTE" && active && (
                  <Link className="button button-table" to={`/inspections/${item.id}`}>Video call</Link>
                )}
                {isOfficer && item.inspection_type === "SELF" && (
                  <Link className="button button-table" to={`/inspections/${item.id}/self`}>Photos</Link>
                )}
                {assignable && (
                  <button className="button button-table" type="button" onClick={() => setAssigning(assigning === item.id ? null : item.id)}>
                    {item.surveyor_id ? "Reassign" : "Assign"}
                  </button>
                )}
                {isOfficer && active && (
                  <button className="button button-table" type="button" disabled={cancel.isPending}
                    onClick={() => window.confirm("Cancel this inspection?") && cancel.mutate(item.id)}>
                    Cancel
                  </button>
                )}
              </div>
            </div>
            {assigning === item.id && (
              <AssignForm inspection={item} onDone={(message) => { setAssigning(null); onDone(message); }} onError={onError} />
            )}
          </li>
        );
      })}
    </ul>
  );
}

function SurveyorSelect({ name, required = false }: { name: string; required?: boolean }) {
  const surveyors = useQuery({ queryKey: ["surveyors", "assignable"], queryFn: listSurveyors });
  return (
    <select name={name} required={required} defaultValue="" disabled={surveyors.isLoading}>
      <option value="">{required ? "Choose a surveyor" : "Assign later"}</option>
      {(surveyors.data ?? []).map((surveyor) => {
        const full = surveyor.active_claim_count >= surveyor.max_active_inspections;
        const away = ["UNAVAILABLE", "ON_LEAVE", "INACTIVE"].includes(surveyor.availability_status);
        return (
          <option key={surveyor.id} value={surveyor.id} disabled={full || away}>
            {surveyor.name} — {surveyor.active_claim_count}/{surveyor.max_active_inspections} active
            {surveyor.region ? ` · ${surveyor.region}` : ""}{away ? " · unavailable" : full ? " · full" : ""}
          </option>
        );
      })}
    </select>
  );
}

function AssignForm({
  inspection,
  onDone,
  onError,
}: {
  inspection: Inspection;
  onDone: (message: string) => void;
  onError: (problem: unknown) => void;
}) {
  const assign = useMutation({
    mutationFn: (body: { surveyor_id: number; scheduled_start: string | null }) => assignInspection(inspection.id, body),
    onSuccess: () => onDone("Surveyor assigned."),
    onError,
  });
  const needsTime = inspection.inspection_type !== "SELF";
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    assign.mutate({
      surveyor_id: Number(form.get("surveyor_id")),
      scheduled_start: localInputToIso(String(form.get("scheduled_start") ?? "")),
    });
  }
  return (
    <form className="inline-form" onSubmit={submit}>
      <label className="form-field"><span>Surveyor <em>*</em></span><SurveyorSelect name="surveyor_id" required /></label>
      {needsTime && (
        <label className="form-field">
          <span>Start time{inspection.inspection_type === "REMOTE" && !inspection.scheduled_start ? <em> *</em> : null}</span>
          <input type="datetime-local" name="scheduled_start"
            required={inspection.inspection_type === "REMOTE" && !inspection.scheduled_start} />
        </label>
      )}
      <button className="button button-primary" type="submit" disabled={assign.isPending}>Assign</button>
    </form>
  );
}

function RemoteInspectionForm({
  claimId,
  onDone,
  onError,
}: {
  claimId: number;
  onDone: (message: string) => void;
  onError: (problem: unknown) => void;
}) {
  const [open, setOpen] = useState(false);
  const request = useMutation({
    mutationFn: (body: { surveyor_id: number | null; scheduled_start: string | null; notes: string | null }) =>
      requestRemoteInspection(claimId, body),
    onSuccess: () => {
      setOpen(false);
      onDone("Video inspection requested. The customer has been notified.");
    },
    onError,
  });
  if (!open) {
    return (
      <button className="button button-secondary panel-footer-button" type="button" onClick={() => setOpen(true)}>
        <Video size={15} /> Request a video inspection
      </button>
    );
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const surveyor = String(form.get("surveyor_id") ?? "");
    request.mutate({
      surveyor_id: surveyor ? Number(surveyor) : null,
      scheduled_start: localInputToIso(String(form.get("scheduled_start") ?? "")),
      notes: String(form.get("notes") ?? "") || null,
    });
  }
  return (
    <form className="inline-form" onSubmit={submit}>
      <label className="form-field"><span>Surveyor</span><SurveyorSelect name="surveyor_id" /></label>
      <label className="form-field"><span>Start time (needed with a surveyor)</span><input type="datetime-local" name="scheduled_start" /></label>
      <label className="form-field form-field-wide"><span>Notes for the surveyor</span><input name="notes" maxLength={2000} /></label>
      <div className="inline-actions">
        <button className="button button-secondary" type="button" onClick={() => setOpen(false)}>Cancel</button>
        <button className="button button-primary" type="submit" disabled={request.isPending}>Request</button>
      </div>
    </form>
  );
}

// Evidence requests -------------------------------------------------------------

function RequestList({
  claimId,
  requests,
  role,
  canAnswer,
  canCancel,
  onDone,
  onError,
}: {
  claimId: number;
  requests: EvidenceRequest[];
  role: Role;
  canAnswer: boolean;
  canCancel: boolean;
  onDone: (message: string) => void;
  onError: (problem: unknown) => void;
}) {
  const fulfil = useMutation({
    mutationFn: fulfilEvidenceRequest,
    onSuccess: () => onDone("Thanks — the request is marked as done."),
    onError,
  });
  const cancel = useMutation({
    mutationFn: cancelEvidenceRequest,
    onSuccess: () => onDone("Request cancelled."),
    onError,
  });
  if (!requests.length) return <p className="muted-text">No evidence has been requested.</p>;
  return (
    <ul className="request-list">
      {requests.map((request) => (
        <li key={request.id} className={request.status === "OPEN" ? "request-open" : ""}>
          <div className="request-head">
            <StatusBadge status={request.status} />
            <span>{formatDate(request.created_at)}{request.due_date ? ` · due ${formatDate(request.due_date)}` : ""}</span>
          </div>
          <p>{request.message}</p>
          {request.required_angles.length > 0 && (
            <p className="muted-text">Needed: {request.required_angles.map(titleCase).join(", ")}</p>
          )}
          {request.status === "OPEN" && canAnswer && (
            <div className="request-answer">
              {(request.required_angles.length ? request.required_angles : [undefined]).map((angle) => (
                <EvidenceUploader
                  key={angle ?? "any"}
                  compact
                  claimId={claimId}
                  angle={angle}
                  evidenceRequestId={request.id}
                  label={angle ? `Add ${titleCase(angle).toLowerCase()}` : "Add files"}
                  onUploaded={() => onDone("File added to the request.")}
                />
              ))}
              <button className="button button-primary" type="button" disabled={fulfil.isPending}
                onClick={() => fulfil.mutate(request.id)}>
                Mark as done
              </button>
            </div>
          )}
          {request.status === "OPEN" && canCancel && role !== "CUSTOMER" && (
            <button className="text-button" type="button" disabled={cancel.isPending}
              onClick={() => cancel.mutate(request.id)}>
              Cancel request
            </button>
          )}
        </li>
      ))}
    </ul>
  );
}

function EvidenceRequestForm({
  claimId,
  onDone,
  onError,
}: {
  claimId: number;
  onDone: (message: string) => void;
  onError: (problem: unknown) => void;
}) {
  const [open, setOpen] = useState(false);
  const create = useMutation({
    mutationFn: (body: { message: string; required_angles: EvidenceAngle[]; due_date: string | null }) =>
      createEvidenceRequest(claimId, body),
    onSuccess: () => {
      setOpen(false);
      onDone("Request sent. The claim waits for the customer's reply.");
    },
    onError,
  });
  if (!open) {
    return (
      <button className="button button-secondary panel-footer-button" type="button" onClick={() => setOpen(true)}>
        Request more evidence
      </button>
    );
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    create.mutate({
      message: String(form.get("message")),
      required_angles: form.getAll("angles").map(String) as EvidenceAngle[],
      due_date: String(form.get("due_date") ?? "") || null,
    });
  }
  return (
    <form className="stack-form" onSubmit={submit}>
      <label className="form-field"><span>What do you need? <em>*</em></span>
        <textarea name="message" required minLength={3} maxLength={2000} rows={3} />
      </label>
      <fieldset className="angle-picker">
        <legend>Required photo angles (optional)</legend>
        {ANGLES.map((angle) => (
          <label key={angle}><input type="checkbox" name="angles" value={angle} /> {titleCase(angle)}</label>
        ))}
      </fieldset>
      <label className="form-field"><span>Due date</span><input type="date" name="due_date" /></label>
      <div className="inline-actions">
        <button className="button button-secondary" type="button" onClick={() => setOpen(false)}>Cancel</button>
        <button className="button button-primary" type="submit" disabled={create.isPending}>Send request</button>
      </div>
    </form>
  );
}

// Assessments -------------------------------------------------------------------

function AssessmentList({
  assessments,
  canApprove,
  onDone,
  onError,
}: {
  assessments: Assessment[];
  canApprove: boolean;
  onDone: (message: string) => void;
  onError: (problem: unknown) => void;
}) {
  const approve = useMutation({
    mutationFn: ({ id, amount }: { id: number; amount: string }) => approveAssessment(id, amount),
    onSuccess: () => onDone("Assessment approved."),
    onError,
  });
  if (!assessments.length) return <p className="muted-text">No damage assessments yet.</p>;
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr><th>Component</th><th>Damage</th><th>Severity</th><th>Estimated</th><th>Approved</th>{canApprove && <th />}</tr>
        </thead>
        <tbody>
          {assessments.map((item) => (
            <tr key={item.id}>
              <td>{item.component}</td>
              <td>{item.damage_type}{item.remarks ? ` · ${item.remarks}` : ""}</td>
              <td>{titleCase(item.severity)}</td>
              <td className="amount-cell">{money(item.estimated_cost)}</td>
              <td className="amount-cell">{item.approved_cost === null ? <StatusBadge status="DRAFT" /> : money(item.approved_cost)}</td>
              {canApprove && (
                <td>
                  {item.approved_cost === null && (
                    <form
                      className="approve-inline"
                      onSubmit={(event) => {
                        event.preventDefault();
                        const amount = String(new FormData(event.currentTarget).get("amount"));
                        approve.mutate({ id: item.id, amount });
                      }}
                    >
                      <input name="amount" aria-label={`Approved cost for ${item.component}`} inputMode="decimal"
                        pattern="[0-9]+(\.[0-9]{1,2})?" required defaultValue={Number(item.estimated_cost).toFixed(2)} />
                      <button className="button button-table" type="submit" disabled={approve.isPending}>Approve</button>
                    </form>
                  )}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
