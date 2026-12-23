// The "Sent to Main" line rule: shown from Start to the first Making row, never after.
import { describe, expect, it } from "vitest";
import { nextSentPending } from "../../../../src/settings/sections/skills/sentLine";

describe("nextSentPending", () => {
  it("doesn't come back after the make ends", () => {
    let shown = nextSentPending(false, { kind: "started" });
    expect(shown).toBe(true);
    shown = nextSentPending(shown, { kind: "making", makingIds: "" });
    expect(shown).toBe(true); // nothing has appeared yet
    shown = nextSentPending(shown, { kind: "making", makingIds: "m1" });
    expect(shown).toBe(false); // a Making row appeared
    shown = nextSentPending(shown, { kind: "making", makingIds: "" });
    expect(shown).toBe(false); // the make ended
  });
});
