// The `show` event: a desktop shell turns this page to an agent's chat, wherever it was.
import { expect, it } from "vitest";
import { parseServerEvent } from "../../src/api/parse";
import { initialState, reduce } from "../../src/state";

const NOW = 1;
const MAIN = { id: "main-1", role: "main", name: "main", state: "idle", is_live: true };
const MANAGER = { id: "s-1", role: "manager", name: "Job apps", state: "idle", is_live: true };

function server(name: string, data: unknown) {
  return {
    type: "server" as const,
    event: parseServerEvent(name, JSON.stringify(data))!,
    now: NOW,
  };
}
const show = (agent: string | null) => server("show", { id: "e1", agent });

it("opens Home at the agent, or at Main without one or for one the tree lacks", () => {
  const withTree = reduce(
    initialState,
    server("tree", { tree: { main: MAIN, managers: [MANAGER] } }),
  );
  const away = reduce(withTree, { type: "view", view: "system" });
  const at = reduce(away, show("s-1"));
  expect([at.view, at.agents.target]).toEqual(["home", "s-1"]);
  expect(reduce(at, show(null)).agents.target).toBeNull();
  expect(reduce(at, show("main-1")).agents.target).toBeNull();
  expect(reduce(at, show("s-gone")).agents.target).toBeNull();
});

it("counts each show, so Home closes an open subagent transcript for it", () => {
  const once = reduce(initialState, show("s-1"));
  expect(reduce(once, show("s-1")).showTick).toBe(once.showTick + 1);
});
