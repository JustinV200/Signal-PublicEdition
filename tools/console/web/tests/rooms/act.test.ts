// What a write's result says on its line.
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { RoomsResult } from "../../src/api/rooms";
import { ActionLine } from "../../src/rooms/act/ActionLine";
import { outcomeOf, thrownOutcome } from "../../src/rooms/act/outcomeOf";
import type { RoomAction } from "../../src/rooms/act/useRoomAction";

const refused: RoomsResult = {
  kind: "refused",
  code: "daemon_down",
  words: "the rooms daemon isn't answering",
  fix: "Start it again.",
  command: "rooms daemon",
  body: {},
};

const UNCERTAIN = "This may have gone through. Check before you try again.";

describe("outcomeOf", () => {
  it.each<[RoomsResult, string, string]>([
    [{ kind: "done" }, "done", "Saved"],
    [
      { kind: "denied", timedOut: false, words: "", body: {} },
      "denied",
      "Not allowed on this PC's desktop. Nothing changed.",
    ],
    [
      { kind: "denied", timedOut: false, words: "No.", body: { saved: ["invite"] } },
      "denied",
      "Only part of this was saved.",
    ],
    [
      { kind: "denied", timedOut: true, words: "", body: {} },
      "denied",
      "Nobody answered in 2 minutes. Nothing changed.",
    ],
    [refused, "failed", "Not saved: the rooms daemon isn't answering"],
    [{ ...refused, code: "daemon_timeout" }, "failed", UNCERTAIN],
    [{ ...refused, code: "daemon_error" }, "failed", UNCERTAIN],
  ])("%j", (result, kind, words) => {
    expect(outcomeOf(result, { lead: "Not saved", done: "Saved" })).toMatchObject({ kind, words });
    expect(outcomeOf(result, { lead: "" })?.isUncertain ?? false).toBe(words === UNCERTAIN);
  });

  it("can't say a write that threw didn't happen", () => {
    expect(thrownOutcome()).toMatchObject({ words: UNCERTAIN, isUncertain: true, code: "" });
  });

  it("says nothing for a quiet success, and keeps a refusal's fix", () => {
    expect(outcomeOf({ kind: "done" }, { lead: "" })).toBeNull();
    expect(outcomeOf(refused, { lead: "" })).toMatchObject({
      fix: "Start it again.",
      command: "rooms daemon",
      code: "daemon_down",
    });
  });

  it.each([
    ["a certain failure", outcomeOf(refused, { lead: "" }), true],
    ["an unknown one", thrownOutcome(), false],
  ])("offers Retry after %s only if nothing can have happened", (_name, outcome, hasRetry) => {
    const action = { isPending: false, outcome, lineRef: { current: null } } as RoomAction;
    const html = renderToStaticMarkup(createElement(ActionLine, { action, onRetry: () => {} }));
    expect(html.includes("Retry")).toBe(hasRetry);
  });
});
