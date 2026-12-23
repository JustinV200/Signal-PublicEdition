// The saved look on load: the theme and High contrast the API returns are
// set on the root; when the API fails, the look the page was served with
// stays (no flash before sign-in); a theme this build doesn't have shows
// Quiet Desk.
import { describe, expect, it } from "vitest";
import type { Appearance } from "../../src/api";
import { applySavedLook } from "../../src/look";

/** A stand-in for <html> as the server sent it (Night Glass, High contrast on): only its dataset is touched. */
function fakeRoot() {
  return { dataset: { theme: "night-glass", contrast: "high" } as DOMStringMap };
}

describe("applySavedLook", () => {
  it.each<[string, () => Promise<Appearance>, { theme: string; contrast: string }]>([
    [
      "the saved values",
      async () => ({ theme: "quiet-desk", highContrast: true }),
      { theme: "quiet-desk", contrast: "high" },
    ],
    [
      "the page's own look when the API fails",
      async () => {
        throw new Error("the console server isn't answering");
      },
      { theme: "night-glass", contrast: "high" },
    ],
    [
      "the default theme for one this build doesn't have",
      async () => ({ theme: "phosphor", highContrast: false }),
      { theme: "quiet-desk", contrast: "off" },
    ],
  ])("applies %s", async (_name, fetchLook, expected) => {
    const root = fakeRoot();
    await applySavedLook(fetchLook, root);
    expect(root.dataset).toEqual(expected);
  });
});
