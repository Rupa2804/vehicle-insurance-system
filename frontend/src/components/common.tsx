import { FileText, LoaderCircle } from "lucide-react";
import type { ReactNode } from "react";

export function titleCase(value: unknown): string {
  return String(value ?? "UNKNOWN")
    .replaceAll("_", " ")
    .toLowerCase()
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

export function sentenceCase(value: unknown): string {
  const text = String(value ?? "UNKNOWN").replaceAll("_", " ").toLowerCase();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function StatusBadge({ status }: { status: unknown }) {
  const normalized = String(status ?? "UNKNOWN").toLowerCase().replaceAll("_", "-");
  return <span className={`status-badge status-${normalized}`}>{sentenceCase(status)}</span>;
}

export function EmptyState({ title, description }: { title: string; description: string }) {
  return (
    <div className="empty-state">
      <div className="empty-icon"><FileText size={20} /></div>
      <strong>{title}</strong>
      <span>{description}</span>
    </div>
  );
}

/**
 * Parse a timestamp from the API. Times are stored in UTC; some databases
 * (SQLite in development) return them without an offset, so a missing
 * offset means UTC, never the browser's local time. Plain dates stay dates.
 */
export function parseApiDate(value: unknown): Date {
  const text = String(value);
  const hasTime = /T\d{2}:\d{2}/.test(text);
  const hasOffset = /(Z|[+-]\d{2}:?\d{2})$/.test(text);
  return new Date(hasTime && !hasOffset ? `${text}Z` : text);
}

export function formatDate(value: unknown): string {
  if (!value) return "Date not recorded";
  const date = parseApiDate(value);
  return Number.isNaN(date.getTime())
    ? String(value)
    : new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(date);
}

export function formatDateTime(value: unknown): string {
  if (!value) return "Not set";
  const date = parseApiDate(value);
  return Number.isNaN(date.getTime())
    ? String(value)
    : new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

export function money(value: unknown): string {
  const amount = Number(value);
  if (value === null || value === undefined || Number.isNaN(amount)) return "—";
  return amount.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

/** Convert a value from <input type="datetime-local"> into an ISO string with offset. */
export function localInputToIso(value: string): string | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date.toISOString();
}

export function Panel({
  title,
  subtitle,
  actions,
  children,
  className = "",
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel detail-panel ${className}`}>
      <div className="panel-heading">
        <div>
          <h2>{title}</h2>
          {subtitle && <p>{subtitle}</p>}
        </div>
        {actions && <div className="panel-actions">{actions}</div>}
      </div>
      <div className="detail-panel-body">{children}</div>
    </section>
  );
}

export function Notice({
  kind,
  children,
  onClose,
}: {
  kind: "success" | "error" | "info";
  children: ReactNode;
  onClose?: () => void;
}) {
  return (
    <div className={`notice notice-${kind}`} role={kind === "error" ? "alert" : "status"}>
      <span>{children}</span>
      {onClose && <button type="button" onClick={onClose} aria-label="Dismiss">×</button>}
    </div>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return <div className="table-loading"><LoaderCircle className="spin" size={20} /><span>{label}</span></div>;
}
