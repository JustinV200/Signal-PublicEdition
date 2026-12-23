// The outcome beside a hardware page's buttons: the newest local action of the page, shown only
// for the slot it belongs to, only once it ended, and not after Dismiss or for a replayed row.
import { describe, expect, it } from "vitest";
import type { ActionName } from "../../../../src/api";
import type { LocalMessage } from "../../../../src/state";
import {
  isHeadSlot,
  WHITEBOARD_ACTIONS,
} from "../../../../src/toolpages/hardware/whiteboard/boardActions";
import { outcomeFor } from "../../../../src/toolpages/hardware/shared/outcomeFor";

const PAGE = WHITEBOARD_ACTIONS;
const HEAD = isHeadSlot;
const ANY = () => true;

function row(
  id: string,
  action: ActionName | null,
  extra: Partial<LocalMessage> = {},
): LocalMessage {
  return {
    id,
    role: "you",
    kind: "action",
    at: 1,
    text: "x",
    origin: action ? { kind: "action", action } : undefined,
    ...extra,
  };
}

const DONE = { delivery: "done", result: "Realign finished." } as const;

describe("outcome beside the button", () => {
  it.each([
    ["no local rows", [], ANY, null, null],
    ["replayed row (no origin)", [row("a", null, DONE)], ANY, null, null],
    ["still running", [row("a", "board.realign", { delivery: "running" })], ANY, null, null],
    [
      "newest row of another slot",
      [row("a", "board.realign", DONE), row("b", "board.todo", DONE)],
      HEAD,
      null,
      null,
    ],
    [
      "done",
      [row("a", "board.realign", DONE)],
      HEAD,
      null,
      { status: "done", words: "Realign finished." },
    ],
    [
      "failed",
      [row("a", "board.realign", { delivery: "failed", error: "busy" })],
      HEAD,
      null,
      { status: "failed", words: "busy" },
    ],
    ["dismissed", [row("a", "board.realign", DONE)], HEAD, "a", null],
  ] as const)("%s", (_name, messages, isSlot, dismissed, expected) => {
    const outcome = outcomeFor([...messages], PAGE, isSlot, dismissed);
    if (expected === null) expect(outcome).toBeNull();
    else expect(outcome).toMatchObject(expected);
  });
});
