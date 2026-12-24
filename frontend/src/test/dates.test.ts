import { describe, expect, it } from "vitest";
import { parseApiDate } from "../components/common";

describe("parseApiDate", () => {
  it("reads timestamps without an offset as UTC", () => {
    expect(parseApiDate("2026-12-23T11:10:18.677294").toISOString()).toBe("2026-12-23T11:10:18.677Z");
  });
  it("keeps explicit offsets", () => {
    expect(parseApiDate("2026-12-23T16:40:00+05:30").toISOString()).toBe("2026-12-23T11:10:00.000Z");
    expect(parseApiDate("2026-12-23T11:10:00Z").toISOString()).toBe("2026-12-23T11:10:00.000Z");
  });
  it("leaves plain dates alone", () => {
    expect(parseApiDate("2026-12-23").toISOString()).toBe("2026-12-23T00:00:00.000Z");
  });
});
