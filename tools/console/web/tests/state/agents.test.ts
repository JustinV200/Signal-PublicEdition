// The agent events through the parser and the reducer, as the bridge sends
// them: streamed text grows and the finished message replaces it with no
// duplicate (a late delta stays out), approvals are one card per id until
// resolved, a removed target falls back to main, full auto, the daemon's up and down and
// notes land, an approval card names its asker (`An agent` before the tree),
// each chat row shows only under its own agent, each state gets its fix, and
// the daemon's `queued` delivery is kept. A reported task percent is kept.
import { describe, expect, it } from "vitest";
import { parseServerEvent } from "../../src/api/parse";
import type { AgentNode } from "../../src/api";
import {
  agentFix,
  askerName,
  chatTailKey,
  initialState,
  isRowFor,
  reduce,
  streamsFor,
} from "../../src/state";
import type { AppState, StoreAction } from "../../src/state";

const NOW = 1_000;
const MAIN = { id: "main-1", role: "main", name: "main", state: "working", is_live: true };
const MANAGER = { id: "mgr-1", role: "manager", name: "Job apps", state: "idle", is_live: true };
const PART = { agent: "main-1", messageId: "msg_1", part: 0 };

/** One bridge event, parsed the way the stream parses it. */
function event(name: string, data: unknown): StoreAction {
  const parsed = parseServerEvent(name, JSON.stringify(data));
  if (!parsed) throw new Error(`unknown event ${name}`);
  return { type: "server", event: parsed, now: NOW };
}

function run(events: StoreAction[], from: AppState = initialState): AppState {
  return events.reduce(reduce, from);
}

const tree = (managers: unknown[] = [MANAGER]) => event("tree", { tree: { main: MAIN, managers } });
const delta = (text: string) => event("delta", { id: "d", turnId: "t", ...PART, text });
const finished = (text: string, interrupted = false) =>
  event("message", {
    id: `m-${interrupted}`,
    role: "claude",
    kind: "chat",
    turnId: "t",
    ...PART,
    text,
    interrupted,
    at: NOW,
  });

describe("agent events", () => {
  it("grows a streamed part, then the finished message replaces it once", () => {
    const started = run([tree(), delta("Hel")]);
    const growing = run([delta("lo")], started);
    expect(streamsFor(growing.agents, null).map((s) => s.text)).toEqual(["Hello"]);
    // Each delta changes the log's tail key, so a growing reply keeps the end pinned.
    expect(chatTailKey(growing.agents)).not.toBe(chatTailKey(started.agents));

    // A replayed `streaming` replaces the text instead of appending to it.
    const replayed = run([event("streaming", { id: "s", ...PART, text: "Hello" })], growing);
    expect(streamsFor(replayed.agents, null)[0].text).toBe("Hello");

    const done = run([finished("Hello there", true), delta(" late")], replayed);
    expect(streamsFor(done.agents, null)).toEqual([]);
    expect(done.messages.map((m) => [m.text, m.interrupted])).toEqual([["Hello there", true]]);
  });

  it("keeps a manager's reported task percent, null where none was reported", () => {
    const tree = run([
      event("tree", { tree: { main: MAIN, managers: [{ ...MANAGER, progress_pct: 40 }] } }),
    ]).agents.tree;
    expect([tree?.main?.progressPct, tree?.managers[0].progressPct]).toEqual([null, 40]);
  });

  it("keeps one card per approval id until it is resolved", () => {
    const card = { id: "a-0000beef", agent: "mgr-1", tool: "Bash", description: "rm build", at: 1 };
    const waiting = run([event("approval", card), event("approval", card)]);
    expect(waiting.agents.approvals.map((a) => a.id)).toEqual(["a-0000beef"]);

    const resolved = { id: "r", approvalId: "a-0000beef", agent: "mgr-1", allow: true };
    expect(run([event("approval_resolved", resolved)], waiting).agents.approvals).toEqual([]);
  });

  it("starts busySince when main goes working, keeps it, and clears it when main stops", () => {
    const mainIn = (state: string, now: number): StoreAction => {
      const parsed = parseServerEvent(
        "tree",
        JSON.stringify({ tree: { main: { ...MAIN, state } } }),
      );
      if (!parsed) throw new Error("tree didn't parse");
      return { type: "server", event: parsed, now };
    };
    const working = run([mainIn("idle", 1), mainIn("working", 2), mainIn("working", 3)]);
    expect(working.busySince).toBe(2);
    expect(run([mainIn("stopped", 4)], working).busySince).toBeNull();
  });

  it("targets a manager and falls back to main once it leaves the tree", () => {
    const targeted = run([tree(), { type: "target", agent: "mgr-1" }]);
    expect(targeted.agents.target).toBe("mgr-1");
    expect(run([tree([])], targeted).agents.target).toBeNull();
  });

  it("takes full auto, the daemon's up and down, and notes (main restarted, compaction, usage warnings)", () => {
    const state = run([
      event("full_auto", { on: true }),
      event("daemon", { up: false }),
      event("note", { id: "n1", agent: "main-1", text: "main restarted", priority: 1, at: 5 }),
      event("note", { id: "n2", agent: "mgr-1", text: "compacted", priority: 0, at: 6 }),
    ]);
    expect(state.agents.fullAuto).toBe(true);
    expect(state.agents.daemonUp).toBe(false);
    expect(run([event("daemon", { up: true })], state).agents.daemonUp).toBe(true);
    expect(state.messages.map((m) => [m.kind, m.text])).toEqual([
      ["note", "main restarted"],
      ["note", "compacted"],
    ]);
  });

  it("takes throttled mode, and none from a daemon too old to know it", () => {
    const on = run([
      event("throttled_mode", { on: true, agents: 2, working: 2, waiting: 1 }),
      event("tree", {
        tree: { main: null, managers: [{ id: "m", state: "error", waits_turn: true }] },
      }),
    ]);
    expect(on.agents.throttled).toEqual({ on: true, agents: 2 });
    const waiting = on.agents.tree?.managers[0] ?? null;
    expect(waiting?.waitsTurn).toBe(true);
    expect(agentFix(waiting, false)).toBeNull();
    expect(run([event("throttled_mode", { on: null })], on).agents.throttled).toBeNull();
  });

  it.each([
    ["before the tree", null, "mgr-1", "An agent"],
    ["a manager in the tree", run([tree()]).agents.tree, "mgr-1", "Job apps"],
    ["an id the tree lacks", run([tree()]).agents.tree, "mgr-9", "mgr-9"],
  ])("askerName: %s", (_name, agentTree, agentId, expected) => {
    expect(askerName(agentTree, agentId)).toBe(expected);
  });

  it.each([
    ["a row naming main, shown on main", "main-1", null, true],
    ["a row naming no agent, shown on main", undefined, null, true],
    ["a manager's row, shown on main", "mgr-1", null, false],
    ["a manager's row, shown on that manager", "mgr-1", "mgr-1", true],
    ["main's row, shown on a manager", "main-1", "mgr-1", false],
  ])("%s", (_name, agent, shown, expected) => {
    const row = { id: "r", role: "claude" as const, text: "", at: 0, kind: "chat" as const, agent };
    expect(isRowFor(row, "main-1", shown)).toBe(expected);
  });

  it.each([
    ["main stopped", "main", "stopped", true, "start"],
    ["main not live", "main", "idle", false, "start"],
    ["main in error", "main", "error", true, "start"],
    ["a manager in error", "manager", "error", true, "restart"],
    ["a manager idle", "manager", "idle", true, null],
  ] as const)("%s", (_name, role, state, isLive, expected) => {
    const node = { role, state, isLive } as AgentNode;
    expect(agentFix(node, role === "main")).toBe(expected);
  });

  it("keeps the daemon's queued delivery", () => {
    const parsed = parseServerEvent("delivery", JSON.stringify({ id: "d", status: "queued" }));
    expect(parsed).toMatchObject({ type: "delivery", data: { status: "queued" } });
  });
});
