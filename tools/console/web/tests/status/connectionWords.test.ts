// The header's connection words: server down, no main and main not
// running each read differently and never say "Connected"; main's states sit
// behind `Claude · `; the tooltip starts with the full text, then main's name and model.
import { describe, expect, it } from "vitest";
import type { AgentNode } from "../../src/api";
import { initialState } from "../../src/state";
import type { AppState } from "../../src/state";
import { connectionWords } from "../../src/status";
import { mainTree, serverState } from "../state/serverFixture";

const NOW = Date.parse("2026-11-17T12:00:00Z");
const ONLINE = { ...initialState, connection: { status: "online" } } as const;
const RUNNING = {
  id: "s1",
  kind: "task",
  description: "",
  state: "running",
  progress: "",
  model: null,
  modelLabel: null,
};

/** Online, with main's node changed by `main` (null: no main in the tree). */
function online(main: Partial<AgentNode> | null, busySince: number | null = null): AppState {
  const tree = main === null ? { main: null, managers: [] } : mainTree(main);
  return {
    ...ONLINE,
    server: serverState(),
    busySince,
    agents: { ...initialState.agents, tree },
  };
}

describe("connectionWords", () => {
  it.each<[string, AppState, string, boolean]>([
    [
      "server down",
      { ...initialState, connection: { status: "offline", retryAt: NOW + 3000, since: NOW } },
      "Console server not answering · retrying in 3s",
      true,
    ],
    ["before the first snapshot", ONLINE, "Connecting…", false],
    ["no main", online(null), "No Claude session · Start it on Home", true],
    [
      "main stopped",
      online({ state: "stopped" }),
      "Claude session closed · Start it on Home",
      true,
    ],
    [
      "main's process gone",
      online({ isLive: false }),
      "Claude session closed · Start it on Home",
      true,
    ],
    ["idle", online({}), "Claude · idle", false],
    [
      "working with agents",
      online({ state: "working", subagents: [RUNNING, RUNNING] }, NOW - 42_000),
      "Claude · working 0:42 · 2 agents",
      false,
    ],
    [
      "idle, agents running",
      online({ subagents: [RUNNING] }),
      "Claude · waiting on 1 agent",
      false,
    ],
    [
      "asking the owner",
      online({ state: "awaiting_permission" }),
      "Claude · waiting on you",
      false,
    ],
  ])("%s", (_case, state, text, warn) => {
    const words = connectionWords(state, NOW);
    expect(words.parts.join(" · ")).toBe(text);
    expect(words.title.split("\n")[0]).toBe(text);
    expect(words.warn).toBe(warn);
    // The live region's words hold no clock: a second later they are the same.
    expect(connectionWords(state, NOW + 1000).spoken).toBe(words.spoken);
  });

  it("names main and its model in the tooltip", () => {
    expect(connectionWords(online({}), NOW).title.split("\n")[1]).toBe(
      "Main: main, claude-opus-5-5",
    );
  });
});
