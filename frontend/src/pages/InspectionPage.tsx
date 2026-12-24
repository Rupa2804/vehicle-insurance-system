import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Trash2, Video } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import {
  addFinding,
  cancelVideoSession,
  createVideoSession,
  deleteFinding,
  endVideoSession,
  getInspection,
  listEvidence,
  listFindings,
  listVideoSessions,
  submitReport,
  type FindingInput,
} from "../api/claims";
import { readableError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import {
  formatDateTime,
  localInputToIso,
  Loading,
  money,
  Notice,
  Panel,
  parseApiDate,
  StatusBadge,
  titleCase,
} from "../components/common";
import { EvidenceGallery } from "../components/EvidenceGallery";
import type { Inspection, VideoSession } from "../types";

const WORKING = ["SCHEDULED", "IN_PROGRESS", "SUBMITTED"];
const JOIN_EARLY_MINUTES = 15;
const JOIN_LATE_MINUTES = 120;

function joinWindowOpen(session: VideoSession, now = Date.now()): boolean {
  const start = parseApiDate(session.scheduled_start).getTime();
  return now >= start - JOIN_EARLY_MINUTES * 60_000 && now <= start + JOIN_LATE_MINUTES * 60_000;
}

export function InspectionPage() {
  const inspectionId = Number(useParams().inspectionId);
  const { user } = useAuth();
  const role = user?.role;
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const isStaff = role === "SURVEYOR" || role === "CLAIMS_OFFICER" || role === "MANAGER" || role === "ADMIN";
  const isAssignedSurveyor = (inspection?: Inspection) =>
    role === "SURVEYOR" && inspection?.surveyor_id === user?.surveyor_id;

  const inspection = useQuery({ queryKey: ["inspection", inspectionId], queryFn: () => getInspection(inspectionId) });
  const data = inspection.data;
  const sessions = useQuery({
    queryKey: ["inspection", inspectionId, "sessions"],
    queryFn: () => listVideoSessions(inspectionId),
    enabled: data?.inspection_type === "REMOTE",
    refetchInterval: 30_000,
  });
  const findings = useQuery({
    queryKey: ["inspection", inspectionId, "findings"],
    queryFn: () => listFindings(inspectionId),
    enabled: Boolean(data) && isStaff,
  });
  const evidence = useQuery({
    queryKey: ["claim", data?.claim_id, "evidence"],
    queryFn: () => listEvidence(data!.claim_id),
    enabled: Boolean(data) && role !== "FINANCE",
  });

  const done = (message: string) => {
    setError("");
    setNotice(message);
    void queryClient.invalidateQueries({ queryKey: ["inspection", inspectionId] });
  };
  const fail = (problem: unknown) => {
    setNotice("");
    setError(readableError(problem));
  };

  if (inspection.isLoading) return <Loading label="Loading inspection…" />;
  if (inspection.isError || !data) return <Notice kind="error">{readableError(inspection.error)}</Notice>;

  const working = WORKING.includes(data.status) && data.surveyor_id !== null;
  const canReport = (isAssignedSurveyor(data) || role === "ADMIN") && working;
  const inspectionEvidence = (evidence.data ?? []).filter((item) => item.inspection_id === inspectionId || data.inspection_type !== "SELF");

  return (
    <div className="page-stack">
      <Link className="back-link" to={`/claims/${data.claim_id}`}><ArrowLeft size={15} /> Back to claim</Link>
      <section className="welcome-row">
        <div>
          <div className="eyebrow">{titleCase(data.inspection_type)} inspection</div>
          <h1>Inspection #{data.id}</h1>
          <p className="page-subtitle">
            {data.scheduled_start ? `Scheduled for ${formatDateTime(data.scheduled_start)}. ` : ""}
            {data.surveyor_id ? `Surveyor #${data.surveyor_id}.` : "No surveyor assigned yet."}
          </p>
        </div>
        <StatusBadge status={data.status} />
      </section>
      {notice && <Notice kind="success" onClose={() => setNotice("")}>{notice}</Notice>}
      {error && <Notice kind="error" onClose={() => setError("")}>{error}</Notice>}

      {data.inspection_type === "REMOTE" && (
        <VideoSessions
          inspection={data}
          sessions={sessions.data ?? []}
          loading={sessions.isLoading}
          canManage={isAssignedSurveyor(data) || role === "CLAIMS_OFFICER" || role === "ADMIN"}
          canJoin={role === "CUSTOMER" || isAssignedSurveyor(data)}
          onDone={done}
          onError={fail}
        />
      )}

      {data.findings_summary && (
        <Panel title="Surveyor report" subtitle={data.completed_at ? `Completed ${formatDateTime(data.completed_at)}` : undefined}>
          <p>{data.findings_summary}</p>
          <p className="muted-text">
            Recommendation: {titleCase(data.recommendation)} · Estimated total {money(data.estimated_cost)}
          </p>
        </Panel>
      )}

      {isStaff && (
        <Panel title="Findings" subtitle="Each finding becomes a draft damage assessment when the report is submitted">
          {findings.isLoading ? <Loading /> : (
            <FindingsTable
              inspectionId={inspectionId}
              findings={findings.data ?? []}
              editable={canReport}
              onDone={done}
              onError={fail}
            />
          )}
          {canReport && <FindingForm inspectionId={inspectionId} evidenceIds={inspectionEvidence.map((item) => item.id)} onDone={done} onError={fail} />}
        </Panel>
      )}

      {canReport && <ReportForm inspectionId={inspectionId} hasFindings={(findings.data ?? []).length > 0} onDone={done} onError={fail} />}

      {role !== "FINANCE" && (
        <Panel title="Evidence on this claim" subtitle="Open a file to view it with a short-lived link">
          {evidence.isLoading ? <Loading /> : (
            <EvidenceGallery claimId={data.claim_id} evidence={inspectionEvidence} currentUserId={user?.id} />
          )}
        </Panel>
      )}
    </div>
  );
}

function VideoSessions({
  inspection,
  sessions,
  loading,
  canManage,
  canJoin,
  onDone,
  onError,
}: {
  inspection: Inspection;
  sessions: VideoSession[];
  loading: boolean;
  canManage: boolean;
  canJoin: boolean;
  onDone: (message: string) => void;
  onError: (problem: unknown) => void;
}) {
  const create = useMutation({
    mutationFn: (start: string | null) => createVideoSession(inspection.id, start),
    onSuccess: () => onDone("Video call scheduled. The customer has been notified."),
    onError,
  });
  const end = useMutation({ mutationFn: endVideoSession, onSuccess: () => onDone("Call ended."), onError });
  const cancel = useMutation({ mutationFn: cancelVideoSession, onSuccess: () => onDone("Call cancelled."), onError });
  const hasOpen = sessions.some((session) => session.status === "SCHEDULED" || session.status === "LIVE");
  const canSchedule = canManage && !hasOpen && inspection.surveyor_id !== null && ["SCHEDULED", "IN_PROGRESS"].includes(inspection.status);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    create.mutate(localInputToIso(String(new FormData(event.currentTarget).get("start") ?? "")));
  }

  return (
    <Panel title="Video call" subtitle="Calls are not recorded. You can join from 15 minutes before the start time.">
      {loading ? <Loading /> : sessions.length === 0 ? (
        <p className="muted-text">No call scheduled yet.</p>
      ) : (
        <ul className="session-list">
          {sessions.map((session) => {
            const open = session.status === "SCHEDULED" || session.status === "LIVE";
            return (
              <li key={session.id}>
                <Video size={16} />
                <div>
                  <strong>{formatDateTime(session.scheduled_start)}</strong>
                  <span>{session.started_at ? `Started ${formatDateTime(session.started_at)}` : "Not started"}</span>
                </div>
                <StatusBadge status={session.status} />
                <div className="inline-actions">
                  {open && canJoin && (
                    joinWindowOpen(session)
                      ? <Link className="button button-primary" to={`/video-sessions/${session.id}?inspection=${inspection.id}`}>Join call</Link>
                      : <span className="muted-text">Opens 15 min before</span>
                  )}
                  {open && canManage && (
                    <button className="button button-table" type="button" disabled={end.isPending} onClick={() => end.mutate(session.id)}>End</button>
                  )}
                  {session.status === "SCHEDULED" && canManage && (
                    <button className="button button-table" type="button" disabled={cancel.isPending} onClick={() => cancel.mutate(session.id)}>Cancel</button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {canSchedule && (
        <form className="inline-form" onSubmit={submit}>
          <label className="form-field">
            <span>Start time {inspection.scheduled_start ? `(default ${formatDateTime(inspection.scheduled_start)})` : ""}</span>
            <input type="datetime-local" name="start" required={!inspection.scheduled_start} />
          </label>
          <button className="button button-primary" type="submit" disabled={create.isPending}>Schedule call</button>
        </form>
      )}
    </Panel>
  );
}

function FindingsTable({
  inspectionId,
  findings,
  editable,
  onDone,
  onError,
}: {
  inspectionId: number;
  findings: { id: number; component: string; damage_type: string; severity: string; repair_action: string; estimated_cost: string; notes: string | null }[];
  editable: boolean;
  onDone: (message: string) => void;
  onError: (problem: unknown) => void;
}) {
  const remove = useMutation({
    mutationFn: (id: number) => deleteFinding(inspectionId, id),
    onSuccess: () => onDone("Finding removed."),
    onError,
  });
  if (!findings.length) return <p className="muted-text">No findings recorded yet.</p>;
  const total = findings.reduce((sum, item) => sum + Number(item.estimated_cost), 0);
  return (
    <div className="table-scroll">
      <table>
        <thead><tr><th>Component</th><th>Damage</th><th>Severity</th><th>Action</th><th>Estimate</th>{editable && <th />}</tr></thead>
        <tbody>
          {findings.map((item) => (
            <tr key={item.id}>
              <td>{item.component}</td>
              <td>{item.damage_type}{item.notes ? ` · ${item.notes}` : ""}</td>
              <td>{titleCase(item.severity)}</td>
              <td>{titleCase(item.repair_action)}</td>
              <td className="amount-cell">{money(item.estimated_cost)}</td>
              {editable && (
                <td>
                  <button className="icon-button row-action row-action-danger" type="button"
                    aria-label={`Remove ${item.component}`} onClick={() => remove.mutate(item.id)}>
                    <Trash2 size={14} />
                  </button>
                </td>
              )}
            </tr>
          ))}
          <tr><td colSpan={4}><strong>Total</strong></td><td className="amount-cell">{money(total)}</td>{editable && <td />}</tr>
        </tbody>
      </table>
    </div>
  );
}

function FindingForm({
  inspectionId,
  evidenceIds,
  onDone,
  onError,
}: {
  inspectionId: number;
  evidenceIds: number[];
  onDone: (message: string) => void;
  onError: (problem: unknown) => void;
}) {
  const add = useMutation({
    mutationFn: (body: FindingInput) => addFinding(inspectionId, body),
    onSuccess: () => onDone("Finding added."),
    onError,
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const evidence = String(form.get("evidence_id") ?? "");
    add.mutate(
      {
        component: String(form.get("component")),
        damage_type: String(form.get("damage_type")),
        severity: String(form.get("severity")) as FindingInput["severity"],
        repair_action: String(form.get("repair_action")) as FindingInput["repair_action"],
        estimated_cost: String(form.get("estimated_cost")),
        notes: String(form.get("notes") ?? "") || null,
        evidence_id: evidence ? Number(evidence) : null,
      },
      { onSuccess: () => formElement.reset() },
    );
  }
  return (
    <form className="data-form finding-form" onSubmit={submit}>
      <label className="form-field"><span>Component <em>*</em></span><input name="component" required maxLength={100} placeholder="e.g. Front bumper" /></label>
      <label className="form-field"><span>Damage type <em>*</em></span><input name="damage_type" required maxLength={100} placeholder="e.g. Crack" /></label>
      <label className="form-field"><span>Severity <em>*</em></span>
        <select name="severity" required defaultValue="MODERATE">
          {["LOW", "MODERATE", "HIGH", "SEVERE"].map((value) => <option key={value} value={value}>{titleCase(value)}</option>)}
        </select>
      </label>
      <label className="form-field"><span>Action <em>*</em></span>
        <select name="repair_action" required defaultValue="REPAIR">
          <option value="REPAIR">Repair</option><option value="REPLACE">Replace</option>
        </select>
      </label>
      <label className="form-field"><span>Estimated cost <em>*</em></span>
        <input name="estimated_cost" required inputMode="decimal" pattern="[0-9]+(\.[0-9]{1,2})?" placeholder="0.00" />
      </label>
      <label className="form-field"><span>Photo reference</span>
        <select name="evidence_id" defaultValue="">
          <option value="">None</option>
          {evidenceIds.map((id) => <option key={id} value={id}>Evidence #{id}</option>)}
        </select>
      </label>
      <label className="form-field form-field-wide"><span>Notes</span><input name="notes" maxLength={2000} /></label>
      <div className="form-actions"><button className="button button-primary" type="submit" disabled={add.isPending}>Add finding</button></div>
    </form>
  );
}

function ReportForm({
  inspectionId,
  hasFindings,
  onDone,
  onError,
}: {
  inspectionId: number;
  hasFindings: boolean;
  onDone: (message: string) => void;
  onError: (problem: unknown) => void;
}) {
  const [recommendation, setRecommendation] = useState("APPROVE_REPAIR");
  const send = useMutation({
    mutationFn: (body: { findings_summary: string; recommendation: string; vehicle_condition: string | null }) =>
      submitReport(inspectionId, body),
    onSuccess: () => onDone("Report submitted. A claims officer will review the draft assessments."),
    onError,
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (!window.confirm("Submit the report? Findings can't be changed afterwards.")) return;
    send.mutate({
      findings_summary: String(form.get("summary")),
      recommendation,
      vehicle_condition: String(form.get("vehicle_condition") ?? "") || null,
    });
  }
  const needsFindings = recommendation !== "PHYSICAL_REQUIRED" && !hasFindings;
  return (
    <Panel title="Submit report" subtitle="Your report recommends; a claims officer makes the decision">
      <form className="stack-form" onSubmit={submit}>
        <label className="form-field"><span>Summary <em>*</em></span><textarea name="summary" required minLength={3} maxLength={5000} rows={4} /></label>
        <label className="form-field"><span>Vehicle condition</span><input name="vehicle_condition" maxLength={100} /></label>
        <fieldset className="choice-row">
          <legend>Recommendation</legend>
          {[["APPROVE_REPAIR", "Repair"], ["TOTAL_LOSS", "Total loss"], ["PHYSICAL_REQUIRED", "Needs physical inspection"]].map(([value, label]) => (
            <label key={value}>
              <input type="radio" name="recommendation" value={value} checked={recommendation === value}
                onChange={() => setRecommendation(value)} /> {label}
            </label>
          ))}
        </fieldset>
        {needsFindings && <p className="muted-text">Add at least one finding first.</p>}
        <div className="inline-actions">
          <button className="button button-primary" type="submit" disabled={send.isPending || needsFindings}>Submit report</button>
        </div>
      </form>
    </Panel>
  );
}
