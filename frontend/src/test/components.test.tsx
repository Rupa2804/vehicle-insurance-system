import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Timeline } from "../components/Timeline";
import { renderWithProviders } from "./render";

vi.mock("../api/claims", async (original) => ({
  ...(await original<typeof import("../api/claims")>()),
  unreadCount: vi.fn().mockResolvedValue(3),
  listNotifications: vi.fn().mockResolvedValue([
    { id: 1, claim_id: 7, event_type: "EVIDENCE_REQUESTED", title: "More evidence needed", body: "Please add a rear photo", read_at: null, created_at: "2026-12-23T10:00:00Z" },
  ]),
  markRead: vi.fn().mockResolvedValue(undefined),
  markAllRead: vi.fn().mockResolvedValue(undefined),
}));

const { NotificationBell } = await import("../components/NotificationBell");
const api = await import("../api/claims");

describe("NotificationBell", () => {
  it("shows the unread count and opens the related claim", async () => {
    renderWithProviders(<NotificationBell />);
    const bell = await screen.findByRole("button", { name: "Notifications, 3 unread" });
    await userEvent.click(bell);
    const item = await screen.findByRole("menuitem", { name: /more evidence needed/i });
    await userEvent.click(item);
    expect(api.markRead).toHaveBeenCalledWith(1, expect.anything());
    await waitFor(() => expect(screen.getByText("other page")).toBeInTheDocument());
  });
});

describe("Timeline", () => {
  it("shows the rejection reason and marks internal entries", () => {
    renderWithProviders(
      <Timeline
        events={[
          { id: 2, claim_id: 1, event_type: "CLAIM_REJECTED", from_status: "UNDER_REVIEW", to_status: "REJECTED", details: { reason: "Policy lapsed" }, actor_role: "CLAIMS_OFFICER", internal: false, created_at: "2026-12-23T10:00:00Z" },
          { id: 1, claim_id: 1, event_type: "CLAIM_UPDATED", from_status: null, to_status: null, details: {}, actor_role: "CLAIMS_OFFICER", internal: true, created_at: "2026-12-22T10:00:00Z" },
        ]}
      />,
    );
    expect(screen.getByText("Claim rejected")).toBeInTheDocument();
    expect(screen.getByText("Reason: Policy lapsed")).toBeInTheDocument();
    expect(screen.getByText(/Internal/)).toBeInTheDocument();
  });
});
