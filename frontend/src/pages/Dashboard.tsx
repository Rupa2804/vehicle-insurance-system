import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowUpRight,
  BarChart3,
  CarFront,
  ClipboardCheck,
  FileText,
  RefreshCw,
  ShieldCheck,
  Users,
  type LucideIcon,
} from "lucide-react";
import { Link } from "react-router-dom";
import { readableError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { loadResource } from "../components/resources";
import type { RecordData, Role } from "../types";
import { EmptyState, formatDate, sentenceCase, StatusBadge } from "../components/common";

// Claim statuses in the order a claim moves through them.
const lifecycle = [
  "SUBMITTED",
  "UNDER_REVIEW",
  "INSPECTION_PENDING",
  "INFO_REQUESTED",
  "APPROVED",
  "REJECTED",
  "SETTLED",
];

interface DashboardMetric {
  label: string;
  resource: string;
  note: string;
  statuses?: string[];
  unapproved?: boolean;
}

interface DashboardAction {
  label: string;
  description: string;
  path: string;
  icon: LucideIcon;
}

type DashboardSection = "pipeline" | "queue" | "inspections" | "actions";

interface DashboardProfile {
  title: string;
  description: string;
  primary: { label: string; path: string };
  resources: string[];
  metrics: DashboardMetric[];
  /** What this role sees below the figures, in order. */
  sections: DashboardSection[];
  queue?: {
    title: string;
    statuses?: string[];
    /** Statuses listed before the rest, like claims that need the customer. */
    first?: string[];
    empty: string;
  };
  actions?: DashboardAction[];
}

const OPEN_CLAIM = ["SUBMITTED", "UNDER_REVIEW", "INSPECTION_PENDING", "INFO_REQUESTED", "APPROVED"];
const OPEN_INSPECTION = ["REQUESTED", "SCHEDULED", "IN_PROGRESS", "SUBMITTED"];

const dashboardProfiles: Record<Role, DashboardProfile> = {
  CUSTOMER: {
    title: "Your claims",
    description: "Follow each claim from filing to payment. Anything that needs you is listed first.",
    primary: { label: "Start a claim", path: "/claims" },
    resources: ["claims"],
    metrics: [
      { label: "Open claims", resource: "claims", note: "Filed and not yet settled", statuses: OPEN_CLAIM },
      { label: "Need your input", resource: "claims", note: "Photos or documents requested", statuses: ["INFO_REQUESTED"] },
      { label: "Settled", resource: "claims", note: "Paid in full", statuses: ["SETTLED"] },
    ],
    sections: ["queue", "actions"],
    queue: { title: "Your claims", first: ["INFO_REQUESTED"], empty: "You haven't filed a claim yet." },
    actions: [
      { label: "Report an accident", description: "Record what happened first", path: "/accidents", icon: AlertTriangle },
      { label: "Start a claim", description: "Claim for a reported accident", path: "/claims", icon: FileText },
      { label: "Your policies", description: "Check what you're covered for", path: "/policies", icon: ShieldCheck },
    ],
  },
  AGENT: {
    title: "Customer service",
    description: "Help customers register, record accidents and file claims.",
    primary: { label: "Register a customer", path: "/customers" },
    resources: ["claims", "customers"],
    metrics: [
      { label: "Claims to assist", resource: "claims", note: "Filed, not yet in review", statuses: ["SUBMITTED"] },
      { label: "Waiting on customer", resource: "claims", note: "Evidence requested", statuses: ["INFO_REQUESTED"] },
      { label: "Customers", resource: "customers", note: "Profiles you can help" },
    ],
    sections: ["queue", "actions"],
    queue: { title: "Claims needing attention", statuses: ["SUBMITTED", "INFO_REQUESTED"], first: ["INFO_REQUESTED"], empty: "No claims need help right now." },
    actions: [
      { label: "Register a customer", description: "Create a profile and login", path: "/customers", icon: Users },
      { label: "Register a vehicle", description: "Add a customer's vehicle", path: "/vehicles", icon: CarFront },
      { label: "Manage policies", description: "Create or update cover", path: "/policies", icon: ShieldCheck },
      { label: "Record an accident", description: "File an accident report", path: "/accidents", icon: AlertTriangle },
      { label: "File a claim", description: "Start a claim for a customer", path: "/claims", icon: FileText },
    ],
  },
  CLAIMS_OFFICER: {
    title: "Claims review queue",
    description: "Review claims, request evidence and inspections, approve assessments and decide.",
    primary: { label: "All claims", path: "/claims" },
    resources: ["claims", "inspections", "assessments"],
    metrics: [
      { label: "Claims to review", resource: "claims", note: "Submitted or under review", statuses: ["SUBMITTED", "UNDER_REVIEW"] },
      { label: "Inspection pending", resource: "claims", note: "Waiting on an inspection", statuses: ["INSPECTION_PENDING"] },
      { label: "Waiting on customer", resource: "claims", note: "Evidence requested", statuses: ["INFO_REQUESTED"] },
      { label: "Draft assessments", resource: "assessments", note: "Need your approval", unapproved: true },
    ],
    sections: ["pipeline", "queue", "inspections"],
    queue: { title: "Claims awaiting your review", statuses: ["SUBMITTED", "UNDER_REVIEW"], first: ["SUBMITTED"], empty: "No claims are waiting for review." },
  },
  SURVEYOR: {
    title: "Your inspections",
    description: "Video calls, visits and photo reviews assigned to you.",
    primary: { label: "All inspections", path: "/inspections" },
    resources: ["inspections"],
    metrics: [
      { label: "Open inspections", resource: "inspections", note: "Assigned and not finished", statuses: ["SCHEDULED", "IN_PROGRESS", "SUBMITTED"] },
      { label: "In progress", resource: "inspections", note: "Report still to submit", statuses: ["IN_PROGRESS"] },
      { label: "Completed", resource: "inspections", note: "Reports submitted", statuses: ["COMPLETED", "REFERRED"] },
    ],
    sections: ["inspections"],
  },
  FINANCE: {
    title: "Settlements and payments",
    description: "Settle approved claims and process their payments.",
    primary: { label: "Settlements", path: "/settlements" },
    resources: ["claims", "settlements", "payments"],
    metrics: [
      { label: "Ready for settlement", resource: "claims", note: "Approved claims", statuses: ["APPROVED"] },
      { label: "Settlements in progress", resource: "settlements", note: "Pending or processing", statuses: ["PENDING", "PROCESSING"] },
      { label: "Payments to process", resource: "payments", note: "Pending or processing", statuses: ["PENDING", "PROCESSING"] },
      { label: "Failed payments", resource: "payments", note: "Need a retry", statuses: ["FAILED"] },
    ],
    sections: ["queue"],
    queue: { title: "Approved claims ready for settlement", statuses: ["APPROVED"], empty: "No approved claims are waiting." },
  },
  MANAGER: {
    title: "Operations overview",
    description: "Where claims, inspections and settlements stand across the team.",
    primary: { label: "Reports", path: "/reports" },
    resources: ["claims", "inspections", "settlements"],
    metrics: [
      { label: "Claims in progress", resource: "claims", note: "Filed and not yet decided", statuses: ["SUBMITTED", "UNDER_REVIEW", "INSPECTION_PENDING", "INFO_REQUESTED"] },
      { label: "Open inspections", resource: "inspections", note: "Requested to submitted", statuses: OPEN_INSPECTION },
      { label: "Settlements in progress", resource: "settlements", note: "Pending or processing", statuses: ["PENDING", "PROCESSING"] },
      { label: "Settled claims", resource: "claims", note: "Paid in full", statuses: ["SETTLED"] },
    ],
    sections: ["pipeline", "queue"],
    queue: { title: "Latest claims", empty: "No claims yet." },
  },
  ADMIN: {
    title: "Administration",
    description: "Staff accounts, surveyor profiles and a view of recent claims.",
    primary: { label: "User access", path: "/users" },
    resources: ["users", "surveyors", "claims"],
    metrics: [
      { label: "User accounts", resource: "users", note: "All roles" },
      { label: "Surveyors", resource: "surveyors", note: "Profiles" },
      { label: "Claims", resource: "claims", note: "All statuses" },
    ],
    sections: ["actions", "queue"],
    queue: { title: "Latest claims", empty: "No claims yet." },
    actions: [
      { label: "Manage user access", description: "Create staff accounts", path: "/users", icon: Users },
      { label: "Add a surveyor profile", description: "Needed before a surveyor login", path: "/surveyors", icon: ClipboardCheck },
      { label: "Reports", description: "Settlement and payment totals", path: "/reports", icon: BarChart3 },
    ],
  },
};

const labelForStatus = sentenceCase;

function statusOf(record: RecordData): string {
  return String(record.status ?? "UNKNOWN").toUpperCase();
}

export function Dashboard() {
  const { user } = useAuth();
  const profile = dashboardProfiles[user?.role ?? "CUSTOMER"];
  const query = useQuery({
    queryKey: ["role-dashboard", user?.id, user?.role],
    queryFn: async (): Promise<Record<string, RecordData[]>> => {
      const data: Record<string, RecordData[]> = {};
      await Promise.all(profile.resources.map(async (resource) => {
        data[resource] = await loadResource(resource);
      }));
      return data;
    },
    enabled: Boolean(user),
  });
  const data = query.data ?? {};
  const claims = data.claims ?? [];
  const has = (section: DashboardSection) => profile.sections.includes(section);
  // The claim statuses this role acts on get the accent in the chart.
  const focus = profile.queue?.statuses ?? [];

  const pipeline = (
    <article className="panel chart-panel" key="pipeline">
      <div className="panel-heading">
        <div><h2>Claims by status</h2><p>In the order a claim moves</p></div>
        {claims.length > 0 && <span className="panel-figure">{claims.length} {claims.length === 1 ? "claim" : "claims"}</span>}
      </div>
      {claims.length
        ? <StatusBars claims={claims} focus={focus} />
        : <EmptyState title="No claims yet" description="Counts by status appear once a claim is filed." />}
    </article>
  );
  const queue = profile.queue && <ClaimQueue key="queue" claims={claims} config={profile.queue} />;

  return (
    <div className="page-stack">
      <section className="welcome-row">
        <div>
          <h1>{profile.title}</h1>
          <p className="page-subtitle">{profile.description}</p>
        </div>
        <Link className="button button-secondary" to={profile.primary.path}>
          {profile.primary.label} <ArrowUpRight size={16} strokeWidth={1.5} />
        </Link>
      </section>

      {query.isLoading ? (
        <div className="metric-grid">
          {profile.metrics.map((metric) => <div className="metric-card skeleton" key={metric.label} />)}
        </div>
      ) : query.isError ? (
        <div className="notice notice-error" role="alert">
          <span>{readableError(query.error)}</span>
          <button className="text-button" onClick={() => void query.refetch()}><RefreshCw size={16} strokeWidth={1.5} /> Retry</button>
        </div>
      ) : (
        <>
          <section className="metric-grid" aria-label={`${profile.title}: figures`}>
            {profile.metrics.map((metric) => {
              const records = data[metric.resource] ?? [];
              const value = metric.unapproved
                ? records.filter((record) => record.approved_cost === null || record.approved_cost === undefined).length
                : metric.statuses
                  ? records.filter((record) => metric.statuses?.includes(statusOf(record))).length
                  : records.length;
              return <Metric key={metric.label} label={metric.label} value={value} note={metric.note} />;
            })}
          </section>

          {profile.sections.map((section) => {
            if (section === "pipeline") {
              // The chart and the queue share a row when a role has both.
              return has("queue")
                ? <section className="dashboard-grid" key="pipeline">{pipeline}{queue}</section>
                : pipeline;
            }
            if (section === "queue") return has("pipeline") ? null : queue;
            if (section === "inspections") {
              return <InspectionQueue key="inspections" inspections={data.inspections ?? []} role={user?.role ?? "CUSTOMER"} />;
            }
            return profile.actions?.length ? <QuickActions key="actions" actions={profile.actions} /> : null;
          })}
        </>
      )}
    </div>
  );
}

function ClaimQueue({ claims, config }: { claims: RecordData[]; config: NonNullable<DashboardProfile["queue"]> }) {
  const first = config.first ?? [];
  const rows = claims
    .filter((claim) => !config.statuses || config.statuses.includes(statusOf(claim)))
    .map((claim, index) => ({ claim, index }))
    // Statuses that need action first, then newest first.
    .sort((a, b) => Number(first.includes(statusOf(b.claim))) - Number(first.includes(statusOf(a.claim))) || b.index - a.index)
    .map(({ claim }) => claim);
  const shown = rows.slice(0, 6);
  return (
    <article className="panel recent-panel">
      <div className="panel-heading">
        <div>
          <h2>{config.title}</h2>
          <p>{config.statuses ? `${rows.length} waiting` : rows.length > shown.length ? `Latest ${shown.length} of ${rows.length}` : `${rows.length} in total`}</p>
        </div>
        <Link className="text-link" to="/claims">All claims</Link>
      </div>
      {shown.length ? (
        <div className="recent-list">
          {shown.map((claim, index) => (
            <Link className="recent-row" to={`/claims/${claim.id}`} key={String(claim.id ?? index)}>
              <div className="recent-info">
                <span className="case-ref">{String(claim.claim_number ?? `#${claim.id ?? "—"}`)}</span>
                <span>{labelForStatus(claim.claim_type ?? "Insurance claim")} · {formatDate(claim.created_at)}</span>
              </div>
              <StatusBadge status={claim.status} />
            </Link>
          ))}
        </div>
      ) : <EmptyState title="Nothing here" description={config.empty} />}
    </article>
  );
}

function QuickActions({ actions }: { actions: DashboardAction[] }) {
  return (
    <section className="panel role-actions-panel">
      <div className="panel-heading"><div><h2>Quick actions</h2></div></div>
      <div className="role-actions-grid">
        {actions.map(({ label, description, path, icon: Icon }) => (
          <Link className="role-action-link" to={path} key={label}>
            <Icon className="role-action-icon" size={16} strokeWidth={1.5} />
            <span className="role-action-copy"><strong>{label}</strong><span>{description}</span></span>
            <ArrowUpRight className="role-action-arrow" size={16} strokeWidth={1.5} />
          </Link>
        ))}
      </div>
    </section>
  );
}

function StatusBars({ claims, focus }: { claims: RecordData[]; focus: string[] }) {
  const counts = claims.reduce<Record<string, number>>((totals, claim) => {
    const status = statusOf(claim);
    totals[status] = (totals[status] ?? 0) + 1;
    return totals;
  }, {});
  const extra = Object.keys(counts).filter((status) => !lifecycle.includes(status));
  const rows = [...lifecycle, ...extra].map((status) => ({ status, count: counts[status] ?? 0 }));
  const max = Math.max(...rows.map((row) => row.count), 1);
  return (
    <ol className="status-bars">
      {rows.map(({ status, count }) => (
        <li key={status} className={`${focus.includes(status) ? "status-bar-focus" : ""} ${count ? "" : "status-bar-empty"}`}>
          <span className="status-bar-label">{labelForStatus(status)}</span>
          <span className="status-bar-track"><span style={{ width: `${(count / max) * 100}%` }} /></span>
          <span className="status-bar-count">{count}</span>
        </li>
      ))}
    </ol>
  );
}

function InspectionQueue({ inspections, role }: { inspections: RecordData[]; role: Role }) {
  // Officers see work that needs assigning; surveyors see their open work.
  const queue = inspections.filter((item) => {
    const status = statusOf(item);
    if (role === "SURVEYOR") return ["SCHEDULED", "IN_PROGRESS", "SUBMITTED"].includes(status);
    return status === "REQUESTED" || (item.inspection_type === "SELF" && status === "SUBMITTED" && !item.surveyor_id);
  });
  return (
    <section className="panel recent-panel">
      <div className="panel-heading">
        <div>
          <h2>{role === "SURVEYOR" ? "Your open inspections" : "Inspections to assign"}</h2>
          <p>{role === "SURVEYOR" ? "Scheduled calls, visits and photo reviews" : "Video and physical requests, and submitted self-inspections"}</p>
        </div>
      </div>
      {queue.length ? (
        <div className="recent-list">
          {queue.slice(0, 6).map((item) => (
            <Link className="recent-row" key={String(item.id)}
              to={role !== "SURVEYOR" ? `/claims/${item.claim_id}` : item.inspection_type === "SELF" ? `/inspections/${item.id}/self` : `/inspections/${item.id}`}>
              <div className="recent-info">
                <strong>{labelForStatus(item.inspection_type)} inspection · Claim #{String(item.claim_id)}</strong>
                <span>{item.scheduled_start ? `Scheduled ${formatDate(item.scheduled_start)}` : `Opened ${formatDate(item.inspection_date)}`}</span>
              </div>
              <StatusBadge status={item.status} />
            </Link>
          ))}
        </div>
      ) : <EmptyState title="Nothing waiting" description="New inspection work will appear here." />}
    </section>
  );
}

function Metric({ label, value, note }: { label: string; value: number; note: string }) {
  return (
    <article className="metric-card">
      <span className="metric-label">{label}</span>
      <strong className="metric-value">{value}</strong>
      <span className="metric-note">{note}</span>
    </article>
  );
}

export { EmptyState, formatDate, StatusBadge } from "../components/common";
