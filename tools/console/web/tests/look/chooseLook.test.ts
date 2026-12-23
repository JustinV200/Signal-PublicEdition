// A pick in the switcher: the new theme and High contrast show at once and
// are saved; a failed save shows the saved look again.
import { describe, expect, it } from "vitest";
import type { Appearance } from "../../src/api";
import { chooseLook } from "../../src/look";

const BEFORE: Appearance = { theme: "quiet-desk", highContrast: false };
const PICK: Appearance = { theme: "flight-deck", highContrast: true };

/** A stand-in for <html>, starting on BEFORE. */
function fakeRoot() {
  return { dataset: { theme: BEFORE.theme, contrast: "off" } as DOMStringMap };
}

describe("chooseLook", () => {
  it("shows the pick before the save answers, then saves it", async () => {
    const root = fakeRoot();
    const saved: Appearance[] = [];
    let shownWhileSaving: DOMStringMap | null = null;
    const save = async (look: Appearance) => {
      shownWhileSaving = { ...root.dataset };
      saved.push(look);
      return look;
    };

    expect(await chooseLook(PICK, BEFORE, { save, root })).toEqual(PICK);
    expect(saved).toEqual([PICK]);
    expect(shownWhileSaving).toEqual({ theme: "flight-deck", contrast: "high" });
    expect(root.dataset).toEqual({ theme: "flight-deck", contrast: "high" });
  });

  it("puts the old look back when the save fails", async () => {
    const root = fakeRoot();
    const save = async () => {
      throw new Error("the console server isn't answering");
    };

    const read = async () => {
      throw new Error("still not answering");
    };

    await expect(chooseLook(PICK, BEFORE, { save, read, root })).rejects.toThrow("isn't answering");
    expect(root.dataset).toEqual({ theme: "quiet-desk", contrast: "off" });
  });

  it("shows a look saved elsewhere meanwhile when the save fails", async () => {
    const root = fakeRoot();
    const save = async () => {
      throw new Error("refused");
    };
    const read = async () => ({ theme: "paper", highContrast: false });

    await expect(chooseLook(PICK, BEFORE, { save, read, root })).rejects.toThrow("refused");
    expect(root.dataset).toEqual({ theme: "paper", contrast: "off" });
  });
});
