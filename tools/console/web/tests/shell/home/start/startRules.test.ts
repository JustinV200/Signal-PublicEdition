// Random presses, edits, stops, clicks, restarts and lost or late replies from fixed seeds. What
// must always hold: one press sends at most one POST, an unchanged form never gets a second id
// (so never a second manager) unless its first request is known to have ended, and nothing reads
// as started, denied or failed unless the daemon has it so.
import { describe, expect, it } from "vitest";
import { settle, wiredStore } from "./fakeOwnerDaemon";
import type { Fault } from "./fakeOwnerDaemon";

const SEEDS = 300;
const STEPS = 30;
const FAULTS: Fault[] = ["ok", "ok", "lost_before", "lost_after", "late_call", "late_reply"];

/** A small seeded generator, so a failing seed replays exactly. */
function random(seed: number) {
  let state = seed;
  return (count: number) => {
    state = (state * 48271) % 2147483647;
    return state % count;
  };
}

/** Runs one seed; returns how many managers it made. */
async function run(seed: number): Promise<number> {
  const pick = random(seed);
  const { store, daemon, press, tick } = wiredStore();
  store.edit({ repo: "r", prompt: "a" });
  const ended = new Set<string>();
  /** The last id each text was sent with: going back to a text must reuse it. */
  const sent = new Map<string, string>();
  const doublePress = async () => {
    if (store.snapshot().phase.name !== "form") return press();
    if (!store.snapshot().draft.repo) store.edit({ repo: "r", prompt: "a" });
    const before = daemon.posts.length;
    daemon.failNext(FAULTS[pick(FAULTS.length)]);
    store.press(() => {});
    await press();
    expect(daemon.posts.length - before).toBe(1);
    const body = daemon.posts[before];
    const earlier = sent.get(body.prompt);
    if (earlier && !ended.has(earlier)) expect(body.request).toBe(earlier);
    sent.set(body.prompt, body.request);
  };
  const actions = [
    doublePress,
    doublePress,
    doublePress,
    async () => store.edit({ prompt: ["a", "b"][pick(2)] }),
    async () => store.stopChecking(),
    async () => store.startAnother(),
    async () => store.edit({ repo: "r", prompt: "a" }),
    async () => daemon.end((["started", "denied", "failed"] as const)[pick(3)]),
    async () => daemon.restart(),
    async () => daemon.deliverLate(),
    async () => {
      daemon.failNext(FAULTS[pick(FAULTS.length)]);
      await tick();
    },
    async () => tick(),
  ];

  for (let step = 0; step < STEPS; step++) {
    const before = store.snapshot().phase;
    await actions[pick(actions.length)]();
    await settle();
    const { phase } = store.snapshot();
    const id = daemon.posts.at(-1)?.request ?? "";
    if (phase === before) continue;
    if (phase.name === "started") {
      expect(daemon.managers).toContain(id);
      ended.add(id);
    }
    const end = phase.name === "form" ? phase.notice?.end : undefined;
    if (end === "denied" || end === "failed") {
      expect(daemon.requests.get(id)?.state ?? end).toBe(end);
      ended.add(id);
    }
  }
  expect(new Set(daemon.managers).size).toBe(daemon.managers.length);
  return daemon.managers.length;
}

describe("StartStore under random faults", () => {
  it("never makes two managers from one form or invents an ending", async () => {
    let made = 0;
    for (let seed = 1; seed <= SEEDS; seed++) {
      try {
        made += await run(seed);
      } catch (error) {
        throw new Error(`seed ${seed} failed`, { cause: error });
      }
    }
    // The runs must get as far as managers, or the rules above checked nothing.
    expect(made).toBeGreaterThan(SEEDS / 6);
  });
});
