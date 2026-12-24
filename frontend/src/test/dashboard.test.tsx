import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Role } from "../types";
import { renderWithProviders } from "./render";

let role: Role = "CUSTOMER";
const loaded: string[] = [];

const data: Record<string, Record<string, unknown>[]> = {
  claims: [
    { id: 1, claim_number: "CLM-A", claim_type: "COLLISION", status: "SUBMITTED", created_at: "2026-12-20T10:00:00" },
    { id: 2, claim_number: "CLM-B", claim_type: "COLLISION", status: "INFO_REQUESTED", created_at: "2026-12-21T10:00:00" },
    { id: 3, claim_number: "CLM-C", claim_type: "THEFT", status: "APPROVED", created_at: "2026-12-22T10:00:00" },
  ],
  inspections: [
    { id: 7, claim_id: 1, inspection_type: "REMOTE", status: "SCHEDULED", surveyor_id: 2, scheduled_start: "2026-12-24T10:00:00" },
    { id: 8, claim_id: 3, inspection_type: "REMOTE", status: "COMPLETED", surveyor_id: 2 },
  ],
  settlements: [{ id: 1, status: "PENDING" }],
  payments: [{ id: 1, status: "FAILED" }],
  assessments: [],
  customers: [{ id: 4 }],
  users: [{ id: 1 }, { id: 2 }],
  surveyors: [{ id: 2 }],
};

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({ user: { id: 1, role, email: "person@example.com", customer_id: 4, surveyor_id: 2 } }),
}));
vi.mock("../components/resources", () => ({
  loadResource: async (key: string) => {
    loaded.push(key);
    return data[key] ?? [];
  },
}));

const { Dashboard } = await import("../pages/Dashboard");

async function show(asRole: Role) {
  role = asRole;
  loaded.length = 0;
  renderWithProviders(<Dashboard />);
  await screen.findAllByText(/./, { selector: ".metric-value" });
}

describe("dashboard contents by role", () => {
  beforeEach(() => { loaded.length = 0; });

  it("shows customers their claims, the one needing them first, and no staff panels", async () => {
    await show("CUSTOMER");
    expect(screen.getByRole("heading", { level: 1, name: "Your claims" })).toBeInTheDocument();
    const refs = screen.getAllByText(/^CLM-/).map((node) => node.textContent);
    expect(refs[0]).toBe("CLM-B");
    expect(screen.queryByText("Claims by status")).not.toBeInTheDocument();
    expect(screen.queryByText("Inspections to assign")).not.toBeInTheDocument();
    expect(loaded).toEqual(["claims"]);
  });

  it("shows officers only claims awaiting review, the status chart and inspections to assign", async () => {
    await show("CLAIMS_OFFICER");
    expect(screen.getByText("Claims by status")).toBeInTheDocument();
    expect(screen.getByText("Inspections to assign")).toBeInTheDocument();
    expect(screen.getByText("1 waiting")).toBeInTheDocument();
    expect(screen.queryByText("CLM-C")).not.toBeInTheDocument();
    expect(screen.queryByText("Quick actions")).not.toBeInTheDocument();
  });

  it("shows surveyors only their open inspections", async () => {
    await show("SURVEYOR");
    expect(screen.getByText("Your open inspections")).toBeInTheDocument();
    expect(screen.queryByText("Claims by status")).not.toBeInTheDocument();
    expect(screen.queryByText(/^CLM-/)).not.toBeInTheDocument();
    expect(loaded).toEqual(["inspections"]);
  });

  it("shows finance approved claims ready for settlement and failed payments", async () => {
    await show("FINANCE");
    expect(screen.getByText("Approved claims ready for settlement")).toBeInTheDocument();
    expect(screen.getByText("CLM-C")).toBeInTheDocument();
    expect(screen.queryByText("CLM-A")).not.toBeInTheDocument();
    expect(screen.getByText("Failed payments")).toBeInTheDocument();
    expect(screen.queryByText("Inspections to assign")).not.toBeInTheDocument();
  });
});
