import { describe, expect, it } from "vitest";
import { cn, formatDay, severityTone, statusTone, titleCase } from "@/lib/utils";

describe("formatting helpers", () => {
  it("humanises snake-case labels", () => {
    expect(titleCase("PENDING_CITIZEN_CONFIRMATION")).toBe("Pending Citizen Confirmation");
    expect(titleCase("blocked_crossing")).toBe("Blocked Crossing");
    expect(titleCase(null)).toBe("");
  });

  it("formats dates safely", () => {
    expect(formatDay(null)).toBe("—");
    expect(formatDay("not-a-date")).toBe("—");
    expect(formatDay("2026-01-15T00:00:00Z")).toMatch(/2026/);
  });

  it("maps status and severity tones deterministically", () => {
    expect(statusTone("RESOLVED")).toContain("emerald");
    expect(statusTone("REOPENED")).toContain("rose");
    expect(statusTone("UNKNOWN_STATUS")).toContain("slate");
    expect(severityTone("CRITICAL")).toContain("rose");
    expect(severityTone("LOW")).toContain("sky");
  });

  it("merges class names", () => {
    expect(cn("a", false, null, ["b", "c"], { d: true, e: false })).toBe("a b c d");
  });
});
