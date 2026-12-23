// Reading a shown agent's new messages: debounced, only while the page is visible, nothing at 0,
// and never two requests at once.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { READ_DEBOUNCE_MS, scheduleMarkRead } from "../../src/agents/useMarkShownRead";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe("scheduleMarkRead", () => {
  it("marks the agent read once it has stayed shown for the debounce", () => {
    const mark = vi.fn(() => Promise.resolve());
    scheduleMarkRead({ agentId: "m1", unread: 2, isVisible: true }, { current: false }, mark);
    vi.advanceTimersByTime(READ_DEBOUNCE_MS - 1);
    expect(mark).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1);
    expect(mark).toHaveBeenCalledWith("m1");
  });

  it.each([
    ["the page is hidden", { agentId: "m1", unread: 2, isVisible: false }, false],
    ["nothing is unread", { agentId: "m1", unread: 0, isVisible: true }, false],
    ["a read is already running", { agentId: "m1", unread: 2, isVisible: true }, true],
  ])("does nothing when %s", (_name, shown, isInFlight) => {
    const mark = vi.fn(() => Promise.resolve());
    scheduleMarkRead(shown, { current: isInFlight }, mark);
    vi.advanceTimersByTime(READ_DEBOUNCE_MS * 2);
    expect(mark).not.toHaveBeenCalled();
  });

  it("cancels when the agent changes before the debounce ends", () => {
    const mark = vi.fn(() => Promise.resolve());
    const cancel = scheduleMarkRead(
      { agentId: "m1", unread: 1, isVisible: true },
      { current: false },
      mark,
    );
    cancel?.();
    vi.advanceTimersByTime(READ_DEBOUNCE_MS * 2);
    expect(mark).not.toHaveBeenCalled();
  });
});
