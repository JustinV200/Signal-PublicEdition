// The hooks on the one room store: a sign-out, the limit on a read, and what is working.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { UnauthorizedError } from "../../../src/api/client";
import {
  refreshRoom,
  useRoomHead,
  useRoomPart,
  useRoomWorking,
} from "../../../src/rooms/live/useRoomReads";
import { DETAIL } from "./detail";

// For the hook's test: no DOM here, so React's hooks are stood in for. A store's subscribes
// (run on mount only, before the later effects) and the effects are collected, then run by hand.
const hook = vi.hoisted(() => ({
  subscribes: [] as (() => () => void)[],
  effects: [] as (() => void)[],
  dispatch: vi.fn(),
  getRoom: vi.fn(),
}));
vi.mock("react", async (original) => ({
  ...(await original<object>()),
  useCallback: (callback: unknown) => callback,
  useEffect: (effect: () => void) => hook.effects.push(effect),
  useSyncExternalStore: (subscribe: (l: () => void) => () => void, read: () => unknown) => {
    hook.subscribes.push(() => subscribe(() => {}));
    return read();
  },
}));
vi.mock("../../../src/state", () => ({ useStore: () => ({ dispatch: hook.dispatch }) }));
vi.mock("../../../src/api/rooms", async (original) => ({
  ...(await original<object>()),
  getRoom: hook.getRoom,
}));

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe("room read hooks", () => {
  it("does not sign a new sign-in straight out on a flag left from the old one", async () => {
    hook.getRoom.mockRejectedValueOnce(new UnauthorizedError()).mockResolvedValue(DETAIL);
    const Screen = () => void useRoomHead("r");
    /** A child that reads nothing: React runs its effects before the screen's. */
    const Child = () => void useRoomPart("r", null);
    const render = (component: () => void) => {
      hook.subscribes = [];
      hook.effects = [];
      component();
      return { subscribes: hook.subscribes, effects: hook.effects };
    };
    /** First renders, then each component's effects, child first; returns the unmount. */
    const mount = () => {
      const cleanups = [render(Child), render(Screen)].flatMap(({ subscribes, effects }) => {
        const done = subscribes.map((subscribe) => subscribe());
        effects.forEach((effect) => effect());
        return done;
      });
      return () => cleanups.forEach((cleanup) => cleanup());
    };
    const unmount = mount();
    await vi.advanceTimersByTimeAsync(0);
    render(Screen).effects.forEach((effect) => effect()); // the redraw that sees the 401
    expect(hook.dispatch).toHaveBeenCalledTimes(1);
    unmount();

    mount(); // signed in again
    await vi.advanceTimersByTimeAsync(0);
    expect(hook.dispatch).toHaveBeenCalledTimes(1);
    expect(hook.getRoom).toHaveBeenCalledTimes(2);
  });

  it("gives a hung read up after 30 s, so the next press reads again", async () => {
    // The native limit doesn't run on the fake clock.
    const limit = vi.spyOn(AbortSignal, "timeout").mockImplementation((ms) => {
      const controller = new AbortController();
      setTimeout(() => controller.abort(new DOMException("timed out", "TimeoutError")), ms);
      return controller.signal;
    });
    hook.getRoom
      .mockReset()
      .mockImplementation(
        (_room, _parts, signal?: AbortSignal) =>
          new Promise((_, reject) =>
            signal?.addEventListener("abort", () => reject(signal.reason)),
          ),
      );
    hook.subscribes = [];
    useRoomHead("hung");
    const close = hook.subscribes[0]();
    await vi.advanceTimersByTimeAsync(29_000);
    expect(useRoomHead("hung").error).toBeNull();
    await vi.advanceTimersByTimeAsync(1_000);
    expect(useRoomHead("hung").error?.error).toBe("the console took too long to answer");
    refreshRoom("hung");
    await vi.advanceTimersByTimeAsync(0);
    expect(hook.getRoom).toHaveBeenCalledTimes(2);
    close();
    limit.mockRestore();
  });

  it("reads the agent part for whoever shows what is working", async () => {
    hook.getRoom.mockReset().mockResolvedValue(DETAIL);
    hook.subscribes = [];
    useRoomWorking("w");
    hook.subscribes.forEach((subscribe) => subscribe());
    await vi.advanceTimersByTimeAsync(0);
    expect(hook.getRoom).toHaveBeenCalledWith("w", ["agent"], expect.any(AbortSignal));
  });
});
