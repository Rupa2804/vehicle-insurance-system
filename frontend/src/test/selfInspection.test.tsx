import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Checklist } from "../types";
import { renderWithProviders } from "./render";

const checklist = vi.fn<() => Promise<Checklist>>();
const submit = vi.fn();

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({ user: { id: 1, role: "CUSTOMER", customer_id: 4, surveyor_id: null } }),
}));
vi.mock("../api/claims", async (original) => ({
  ...(await original<typeof import("../api/claims")>()),
  getInspection: vi.fn().mockResolvedValue({ id: 5, claim_id: 3, inspection_type: "SELF", status: "IN_PROGRESS", surveyor_id: null }),
  getChecklist: () => checklist(),
  submitSelfInspection: (...args: unknown[]) => submit(...args),
}));

const { SelfInspectionPage } = await import("../pages/SelfInspectionPage");
const angles = ["FRONT", "REAR", "LEFT", "RIGHT", "ODOMETER", "CLOSE_UP"] as const;

function makeChecklist(done: number): Checklist {
  return {
    inspection_id: 5, inspection_type: "SELF", status: "IN_PROGRESS",
    complete: done === angles.length,
    items: angles.map((angle, index) => ({ angle, required: true, evidence_ids: index < done ? [index + 1] : [], done: index < done })),
  };
}

describe("SelfInspectionPage", () => {
  beforeEach(() => {
    checklist.mockReset();
    submit.mockReset();
  });

  it("keeps submit disabled until every required photo is taken", async () => {
    checklist.mockResolvedValue(makeChecklist(5));
    renderWithProviders(<SelfInspectionPage />, { path: "/inspections/:inspectionId/self", route: "/inspections/5/self" });
    expect(await screen.findByText("5 of 6 required photos done")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /submit for review/i })).toBeDisabled();
    expect(screen.getAllByText("Take photo")).toHaveLength(1);
  });

  it("submits when complete and explains a surveyor reviews it", async () => {
    checklist.mockResolvedValue(makeChecklist(6));
    submit.mockResolvedValue({ id: 5, status: "SUBMITTED" });
    renderWithProviders(<SelfInspectionPage />, { path: "/inspections/:inspectionId/self", route: "/inspections/5/self" });
    await userEvent.click(await screen.findByRole("button", { name: /submit for review/i }));
    expect(submit).toHaveBeenCalled();
    expect(await screen.findByText(/does not approve the claim by itself/i)).toBeInTheDocument();
  });
});
