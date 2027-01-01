import { describe, expect, it } from "vitest";
import { normalizeCharacterPreference, safeDisplayName } from "./officePreferences";

describe("office character preferences", () => {
  it("keeps missing or invalid appearance values on automatic assignment", () => {
    expect(normalizeCharacterPreference({ name: "Service" }, "fallback")).toEqual({
      name: "Service", role: "operator", palette: -1, bubble: true, animation: true,
    });
    for (const palette of [undefined, Number.NaN, Number.POSITIVE_INFINITY]) {
      expect(normalizeCharacterPreference({ name: "Service", palette }, "fallback").palette).toBe(-1);
    }
    expect(normalizeCharacterPreference({ name: "Service", palette: 30 }, "fallback").palette).toBe(29);
    expect(normalizeCharacterPreference({ name: "Service", palette: -2 }, "fallback").palette).toBe(-1);
    expect(normalizeCharacterPreference({ name: "Service", palette: 1.5 }, "fallback").palette).toBe(1);
  });

  it("preserves valid choices and safely restores invalid role and display name", () => {
    expect(normalizeCharacterPreference({ name: " <operator> ", role: "engineer", palette: 29, bubble: false, animation: false }, "fallback"))
      .toEqual({ name: "operator", role: "engineer", palette: 29, bubble: false, animation: false });
    expect(normalizeCharacterPreference({ name: "", role: "administrator" as never, palette: 0 }, "Service"))
      .toEqual({ name: "Service", role: "operator", palette: 0, bubble: true, animation: true });
    expect(safeDisplayName("  <admin>  ", "Service")).toBe("admin");
  });
});
