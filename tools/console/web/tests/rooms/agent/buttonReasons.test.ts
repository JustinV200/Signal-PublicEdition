// Why Compact and Clear are off: the panel never offers what it couldn't check.
import { describe, expect, it } from "vitest";
import type { AgentPart } from "../../../src/api/rooms";
import { buttonReasons } from "../../../src/rooms/agent/buttonReasons";
import type { ButtonFacts } from "../../../src/rooms/agent/buttonReasons";

const data = (enabled = true) => ({ data: { enabled } as AgentPart, error: null });
const failed = (code: string) => ({
  data: null,
  error: { error: "x", fix: "", command: "", code },
});
const facts: ButtonFacts = {
  blockedWhy: null,
  ownerBlockedWhy: null,
  part: data(),
  canClear: true,
};
const UNSAVED = "Save your recovery code first";
const NOT_OWNER = "Only the owner, or a manager allowed to clear";

describe("buttonReasons", () => {
  it.each<[string, Partial<ButtonFacts>, string | null, string | null]>([
    ["a manager with the power", {}, null, null],
    ["a plain member, or without the power", { canClear: false }, null, NOT_OWNER],
    ["blocked, over all else", { blockedWhy: "Ended", canClear: false }, "Ended", "Ended"],
    ["not read", { part: { data: null, error: null } }, "Reading…", "Reading…"],
    [
      "unreadable",
      { part: failed("daemon_down") },
      "Couldn't check the room agent",
      "Couldn't check the room agent",
    ],
    [
      "not built",
      { part: failed("not_built"), ownerBlockedWhy: UNSAVED },
      "Not available yet",
      "Not available yet",
    ],
    [
      "off",
      { part: data(false), canClear: false },
      "The room agent is off here",
      "The room agent is off here",
    ],
    ["unsaved recovery code", { ownerBlockedWhy: UNSAVED }, null, UNSAVED],
  ])("when %s", (_name, over, compact, clear) => {
    expect(buttonReasons({ ...facts, ...over })).toEqual({ compact, clear });
  });
});
