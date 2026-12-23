// What must always hold while a second window, failed reads and failed saves get in the way:
// a save adds only what you ticked, every held thing can be unticked, and what isn't known off
// keeps its off button. Seeded, so a failing seed replays.
import { describe, expect, it } from "vitest";
import {
  isQuiet,
  NO_TOOLS,
  pickRows,
  stillOn,
} from "../../../../../src/toolpages/comms/rooms/settings/access/picks";
import {
  knownOf,
  mayBeOn,
  NO_CHANGE,
  settled,
  shownList,
  toggled,
} from "../../../../../src/toolpages/comms/rooms/settings/form";
import { rowPlan } from "../../../../../src/toolpages/comms/rooms/settings/share/reportWords";

const PICKS = ["Read", "Shell", "Agent", "mcp__mail__*", "mcp__mail__send", "mcp__gone__x"];
const TOOLS = { builtin: ["Read", "Shell", "Agent"], servers: ["mail"] };
const PARTS = ["files", "information", "scripts"] as const;

type Part = (typeof PARTS)[number];
interface Server {
  picks: string[];
  fullAuto: boolean;
  ticked: Part[];
}

function seeded(seed: number) {
  let state = seed;
  return (below: number) => {
    state = (state * 48271) % 2147483647;
    return state % below;
  };
}

const view = (server: Server | null) => ({
  data: server && {
    access: {
      toolPicks: [...server.picks],
      fullAuto: server.fullAuto,
      contribute: null,
      contributing: null,
    },
    unchecked: [],
  },
  error: server ? null : { code: "daemon", error: "no" },
});

const report = (ticked: Part[]) => ({
  ticked: [...ticked],
  information: "hi",
  files: [],
  scripts: [],
  collecting: false,
  tooBig: false,
});

/** One window over a server that others change; each step is one thing that can happen. */
function run(seed: number) {
  const next = seeded(seed);
  const pick = <T>(list: readonly T[]) => list[next(list.length)] as T;
  const server: Server = { picks: [], fullAuto: false, ticked: [] };
  let seen: Server = structuredClone(server);
  let change = NO_CHANGE;
  let mine: string[] = [];

  const read = () => {
    const ok = next(4) > 0;
    const known = knownOf(view(ok ? server : null) as never, "access");
    if (ok) seen = structuredClone(server);
    else expect(mayBeOn(known, () => true)).toBe(true);
    if (ok) expect(mayBeOn(known, (a) => !a.fullAuto)).toBe(server.fullAuto);
  };
  const tick = () => {
    const item = pick(PICKS);
    const wasShown = shownList(seen.picks, change).includes(item);
    change = toggled(settled(change, seen.picks), item, seen.picks);
    mine = wasShown ? mine.filter((each) => each !== item) : [...mine, item];
  };
  const elsewhere = () => {
    const item = pick(PICKS);
    server.picks = server.picks.includes(item)
      ? server.picks.filter((each) => each !== item)
      : [...server.picks, item];
    if (next(4) === 0) server.fullAuto = !server.fullAuto;
    const part = pick(PARTS);
    server.ticked = server.ticked.includes(part)
      ? server.ticked.filter((each) => each !== part)
      : [...server.ticked, part];
  };
  const save = () => {
    const sent = settled(change, seen.picks);
    const before = [...server.picks];
    for (const item of sent.add) expect(mine).toContain(item);
    if (next(4) === 0) return; // the removal fails, so nothing is added either
    server.picks = server.picks.filter((each) => !sent.remove.includes(each));
    if (next(3) > 0) server.picks = [...new Set([...server.picks, ...sent.add])];
    for (const item of server.picks) expect([...before, ...sent.add]).toContain(item);
    const after = { toolPicks: server.picks, fullAuto: server.fullAuto };
    const said = stillOn(after, sent.remove);
    if (server.fullAuto || server.picks.length) {
      expect(said.map((each) => each.words)).not.toContain(NO_TOOLS);
    }
    seen = structuredClone(server);
    change = settled(change, server.picks);
  };
  const row = () => {
    const part = pick(PARTS);
    const draft = pick([{}, { on: true }, { on: false }, { information: "new" }]);
    const plan = rowPlan(part, report(seen.ticked), draft);
    if (!plan.change || !("part" in plan.change)) return;
    expect(plan.change.part).toBe(part);
    // `on` goes only with a box that shows ticked.
    expect(plan.change.on).toBe(plan.isOn);
    if (plan.change.on) server.ticked = [...new Set([...server.ticked, part])];
    else server.ticked = server.ticked.filter((each) => each !== part);
  };

  for (let step = 0; step < 40; step++) {
    pick([read, tick, elsewhere, save, row])();
    const held = shownList(seen.picks, settled(change, seen.picks));
    for (const tools of [TOOLS, null]) {
      const rows = pickRows(tools, [...seen.picks, ...change.add]).map((each) => each.pick);
      for (const item of held) expect(rows).toContain(item);
    }
    if (held.includes("Shell")) expect(isQuiet(held)).toBe(false);
  }
}

describe("consent rules", () => {
  it("hold over 200 seeded runs", () => {
    for (let seed = 1; seed <= 200; seed++) {
      try {
        run(seed);
      } catch (error) {
        throw new Error(`seed ${seed}: ${String(error)}`);
      }
    }
  });

  it("unticking two report rows before a read sends each its own part only", () => {
    const saved = report(["files", "scripts"]);
    for (const part of ["files", "scripts"] as const) {
      expect(rowPlan(part, saved, { on: false }).change).toEqual({ part, on: false });
    }
  });

  it("removing a tool keeps one another window added", () => {
    const change = toggled(NO_CHANGE, "Read", ["Read"]);
    expect(change).toEqual({ add: [], remove: ["Read"] });
    expect(shownList(["Read", "Shell"], settled(change, ["Read", "Shell"]))).toEqual(["Shell"]);
  });
});
