// The Home tree's state sentences: which one shows for a tree, a stopped daemon or no server.
import { describe, expect, it } from "vitest";
import { initialState } from "../../../../src/state";
import type { AgentsState } from "../../../../src/state";
import {
  CANT_READ_CONSOLE,
  CANT_READ_DAEMON,
  NO_AGENTS,
  READING,
  treeWords,
} from "../../../../src/shell/home/tree/treeWords";

const NODE = { id: "main-1" } as NonNullable<AgentsState["tree"]>["main"];
const EMPTY = { main: null, managers: [] };
const WITH_MAIN = { main: NODE, managers: [] };

describe("treeWords", () => {
  it.each([
    ["no tree, console offline", null, null, "offline", CANT_READ_CONSOLE],
    ["a tree, daemon down", WITH_MAIN, false, "online", CANT_READ_DAEMON],
    ["no tree yet, online", null, null, "online", READING],
    ["an empty tree", EMPTY, true, "online", NO_AGENTS],
    ["a tree with main", WITH_MAIN, true, "online", null],
  ])("%s", (_name, tree, daemonUp, status, expected) => {
    const state = {
      agents: { ...initialState.agents, tree, daemonUp },
      connection: { ...initialState.connection, status },
    } as Parameters<typeof treeWords>[0];
    expect(treeWords(state)).toBe(expected);
  });
});
