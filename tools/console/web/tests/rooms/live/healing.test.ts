// Random failures, recoveries, sign-outs, events, presses, tabs and closings against the real
// store, on a fake clock: a failed part is never a dead end, and nothing reads in a loop.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createWorld, randomFrom } from "./healingWorld";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

async function play(seed: number) {
  const random = randomFrom(seed);
  const world = createWorld(seed, random);
  for (let turn = 0; turn < 30; turn += 1) {
    world.step(world.names[random(world.names.length)]);
    await vi.advanceTimersByTimeAsync([0, 50, 199, 700, 30_000][random(5)]);
  }
  // With nothing more happening, the reading stops, whatever is still broken.
  await world.settle();
  const settled = world.reads();
  await vi.advanceTimersByTimeAsync(300_000);
  world.check(world.reads() === settled, "reads on its own");
  await world.recover((["resync", "press", "list event"] as const)[seed % 3]);
  expect(world.wrong).toEqual([]);
}

describe("a failed part", () => {
  it("heals with any read once the daemon answers, with no loop", async () => {
    for (let seed = 1; seed <= 150; seed += 1) await play(seed);
  });
});
