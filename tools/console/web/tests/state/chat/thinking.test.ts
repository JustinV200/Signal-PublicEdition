// The thinking radar's rule: from the owner's send to the first streamed word or
// reply, queued when the daemon says so, gone on a failure or when the agent's
// state says it.
import { describe, expect, it } from "vitest";
import { THINKING_IDLE_GRACE_MS, thinkingPhase } from "../../../src/state";
import type { LocalMessage, ThinkingInput } from "../../../src/state";

const SENT = 1_000_000;

function mine(partial: Partial<LocalMessage> = {}): LocalMessage {
  return {
    id: "m1",
    role: "you",
    kind: "chat",
    text: "hi",
    at: SENT,
    delivery: "sent",
    ...partial,
  };
}

describe("thinkingPhase", () => {
  it.each([
    ["nothing sent yet", { last: undefined }, "none"],
    ["the reply came", { last: { ...mine(), role: "claude" } }, "none"],
    ["a button's row is newest", { last: mine({ kind: "action" }) }, "none"],
    [
      "sending to an idle agent",
      { last: mine({ delivery: "sending" }), agentState: "idle" },
      "thinking",
    ],
    ["sent, agent working", {}, "thinking"],
    ["sent, idle within the grace", { agentState: "idle", now: SENT + 5000 }, "thinking"],
    [
      "sent, idle past the grace (an old send replayed)",
      { agentState: "idle", now: SENT + THINKING_IDLE_GRACE_MS + 1 },
      "none",
    ],
    ["queued behind a running turn", { last: mine({ delivery: "queued" }) }, "queued"],
    [
      "queued while the earlier turn streams",
      { last: mine({ delivery: "queued" }), streamStarts: [SENT - 5000] },
      "queued",
    ],
    ["the answer started streaming", { streamStarts: [SENT + 500] }, "none"],
    ["the send failed", { last: mine({ delivery: "failed" }) }, "none"],
    ["waiting on an approval", { agentState: "awaiting_permission" }, "none"],
    ["agent stopped", { last: mine({ delivery: "sending" }), agentState: "stopped" }, "none"],
  ] as const)("%s", (_name, overrides, expected) => {
    const input: ThinkingInput = {
      last: mine(),
      streamStarts: [],
      agentState: "working",
      now: SENT + 1000,
      ...overrides,
    };
    expect(thinkingPhase(input)).toBe(expected);
  });
});
