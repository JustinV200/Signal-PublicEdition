// A recovery code is never dropped without the owner's Done, and never stored anywhere: random
// sequences of writes, reads and Done against a model.
import { afterAll, describe, expect, it, vi } from "vitest";
import {
  codeAfterRead,
  heldCodeOf,
  holdRecoveryCode,
  releaseRecoveryCode,
} from "../../../../../src/toolpages/comms/rooms/recovery/held";
import { readCode } from "../../../../../src/toolpages/comms/rooms/recovery/readCode";

const daemon = vi.hoisted(() => ({
  calls: 0,
  reply: { kind: "done", recoveryCode: null, recoveryKey: null } as object,
}));
vi.mock("../../../../../src/api/rooms", async (original) => ({
  ...(await original<object>()),
  readRecoveryCode: async () => {
    daemon.calls += 1;
    return daemon.reply;
  },
}));

const listeners = new Set<unknown>();
vi.stubGlobal("addEventListener", (type: string, run: unknown) => {
  if (type === "beforeunload") listeners.add(run);
});
vi.stubGlobal("removeEventListener", (_type: string, run: unknown) => listeners.delete(run));
const storage = { getItem: vi.fn(), setItem: vi.fn(), removeItem: vi.fn() };
vi.stubGlobal("localStorage", storage);
vi.stubGlobal("sessionStorage", storage);
afterAll(() => vi.unstubAllGlobals());

const ROOMS = ["a", "b", "c"];

function seeded(seed: number) {
  let state = seed;
  return (below: number) => {
    state = (state * 48271) % 2147483647;
    return state % below;
  };
}

async function runSequence(seed: number): Promise<void> {
  const pick = seeded(seed);
  const model = new Map<string, string>();
  const past: string[] = ["never-given"];
  for (const room of ROOMS) {
    const held = heldCodeOf(room);
    if (held) releaseRecoveryCode(room, held.code);
  }
  for (let step = 0; step < 20; step += 1) {
    const room = ROOMS[pick(ROOMS.length)];
    const code = pick(5) === 0 ? "" : `CODE-${seed}-${step}`;
    const key = pick(2) === 0 ? "key" : null;
    const give = () => {
      if (!code) return;
      past.push(code);
      if (key === null) model.set(room, code);
      else model.delete(room);
    };
    switch (pick(5)) {
      case 0:
        holdRecoveryCode({ room, name: room, code, key });
        give();
        break;
      case 1:
        daemon.reply = { kind: "done", recoveryCode: code || null, recoveryKey: key };
        await readCode(room, room);
        give();
        break;
      case 2: {
        const done = model.get(room) ?? past[0];
        releaseRecoveryCode(room, done);
        model.delete(room);
        break;
      }
      case 3: {
        const old = past[pick(past.length)];
        releaseRecoveryCode(room, old);
        if (model.get(room) === old) model.delete(room);
        break;
      }
      default:
        // A pane opened and closed: it only looks.
        codeAfterRead(null, heldCodeOf(room));
    }
    for (const each of ROOMS) {
      expect(heldCodeOf(each)?.code, `seed ${seed} step ${step}`).toBe(model.get(each));
    }
    expect(listeners.size, `seed ${seed} step ${step}`).toBe(model.size > 0 ? 1 : 0);
  }
}

describe("held recovery codes", () => {
  it("hold exactly the keyless codes nobody has finished with, in memory only", async () => {
    for (let seed = 1; seed <= 200; seed += 1) await runSequence(seed);
    for (const call of Object.values(storage)) expect(call).not.toHaveBeenCalled();
  });

  it("asks once when two readers want the same room's code", async () => {
    daemon.calls = 0;
    daemon.reply = { kind: "done", recoveryCode: "ONE", recoveryKey: null };
    await Promise.all([readCode("d", "D"), readCode("d", "D")]);
    expect(daemon.calls).toBe(1);
    expect(heldCodeOf("d")?.code).toBe("ONE");
  });
});
