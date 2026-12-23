// Live polling: one read every 2 s while the subagent runs, then one last read after it stops.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { startPoller } from "../../../../src/shell/home/transcript/poller";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe("startPoller", () => {
  it("polls while running and stops after one final poll", async () => {
    let running = true;
    const poll = vi.fn(() => Promise.resolve());
    startPoller(poll, () => running, 2000);
    await vi.advanceTimersByTimeAsync(4000);
    expect(poll).toHaveBeenCalledTimes(2);
    running = false;
    await vi.advanceTimersByTimeAsync(2000); // the last read
    await vi.advanceTimersByTimeAsync(10_000);
    expect(poll).toHaveBeenCalledTimes(3);
  });

  it("never starts for a subagent that isn't running, and stop cancels the next read", async () => {
    const idle = vi.fn(() => Promise.resolve());
    startPoller(idle, () => false, 2000);
    const busy = vi.fn(() => Promise.resolve());
    startPoller(busy, () => true, 2000).stop();
    await vi.advanceTimersByTimeAsync(10_000);
    expect(idle).not.toHaveBeenCalled();
    expect(busy).not.toHaveBeenCalled();
  });
});
