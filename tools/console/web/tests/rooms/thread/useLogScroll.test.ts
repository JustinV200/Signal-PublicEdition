// The cases that have failed or could: when the log is looked at, and in what order its events
// come. followLog.random.test.ts covers the same rules at random.
import { afterEach, describe, expect, it, vi } from "vitest";
import type { MessageKind } from "../../../src/api/rooms";
import { useLogScroll } from "../../../src/rooms/thread/scroll/useLogScroll";
import { fakeLog } from "./fakeLog";
import type { FakeRow } from "./fakeLog";
import { mountHook } from "./fakeReact";
import { followLog, row, rows, start } from "./followLog";
import type { Followed } from "./followLog";

vi.mock("react", () => import("./fakeReact"));
afterEach(() => vi.unstubAllGlobals());

function unfold({ log }: Followed) {
  const last = log.rows[log.rows.length - 1];
  last.unfolded = 500;
  last.height += 500;
}

function addSeenLine(target: FakeRow) {
  target.height += 24;
}

describe("useLogScroll", () => {
  // No pointer event anywhere: the keyboard and assistive tech unfold the same way.
  it.each<[string, boolean]>([
    ["once its events came", true],
    ["in the same frame as a message", false],
  ])("leaves a reader who unfolded the last message, %s", (_name, isDelivered) => {
    const hook = start();
    unfold(hook);
    if (isDelivered) hook.log.deliver();
    hook.arrive(row("new"));
    expect(hook.log.top()).toBe(150);
    expect(hook.count()).toBe(1);
  });

  it("is still following after a popover opened at the end", () => {
    const hook = start();
    hook.log.rows[3].hasPopupOpen = true;
    hook.render();
    hook.arrive(row("new"));
    expect(hook.log.distanceFromEnd()).toBe(0);
  });

  it.each<[MessageKind, boolean]>([
    ["chat", true],
    ["ask", true],
    ["reply", false],
    ["compact", false],
    ["clear", false],
  ])("jumps a reader further up to the end for your own %s: %s", (kind, jumps) => {
    const hook = start();
    hook.log.scrollTo(0);
    hook.log.deliver();
    hook.arrive(row("new", { kind, mine: true }));
    expect(hook.log.distanceFromEnd() === 0).toBe(jumps);
  });

  it.each<[string, (hook: Followed) => void]>([
    ["a `Seen by` line wraps", ({ log }) => addSeenLine(log.rows[3])],
    ["the last message folds", ({ log }) => (log.rows[3].height = 40)],
    ["the box gets shorter", ({ log }) => (log.box = 180)],
  ])("keeps a reader at the end there when %s", (_name, change) => {
    const hook = start();
    change(hook);
    hook.log.deliver();
    expect(hook.log.distanceFromEnd()).toBe(0);
    hook.arrive(row("new"));
    expect(hook.log.distanceFromEnd()).toBe(0);
  });

  it.each([
    ["the scroll event first", true],
    ["the resize first", false],
  ])("follows after a hidden log shows and grows, %s", (_name, isScrollFirst) => {
    const hook = start();
    hook.log.isShown = false;
    hook.log.deliver();
    hook.arrive(row("new"));
    hook.log.isShown = true;
    hook.log.deliver();
    addSeenLine(hook.log.rows[4]);
    // A scroll event already queued when the content grew.
    hook.log.scrollTo(hook.log.top() - 1);
    hook.log.deliver(isScrollFirst);
    expect(hook.log.distanceFromEnd()).toBe(0);
  });

  it("follows a row a receipt added, with no new message", () => {
    const hook = start();
    addSeenLine(hook.log.rows[1]);
    hook.render();
    expect(hook.log.distanceFromEnd()).toBe(0);
  });

  it("stops following after small steps up add up", () => {
    const hook = start();
    for (let step = 0; step < 3; step += 1) {
      hook.log.scrollTo(hook.log.top() - 5);
      hook.log.deliver();
    }
    hook.arrive(row("new"));
    expect(hook.log.top()).toBe(135);
  });

  it("doesn't undo a scroll up that growth overtakes", () => {
    const hook = start();
    hook.log.scrollTo(50);
    addSeenLine(hook.log.rows[3]);
    hook.render();
    expect(hook.log.top()).toBe(50);
  });

  it("keeps a reader who scrolled up on their row as it grows above them", () => {
    const hook = start();
    hook.log.scrollTo(120);
    hook.log.deliver();
    addSeenLine(hook.log.rows[0]);
    hook.render();
    expect(hook.log.top()).toBe(144);
  });

  it("holds the row when a line moves from above the view to below it, with no resize", () => {
    const hook = start(8);
    addSeenLine(hook.log.rows[0]);
    hook.render();
    hook.log.deliver();
    hook.log.scrollTo(250);
    hook.log.deliver();
    const offset = () => hook.log.offsetOf(hook.log.rows[2]);
    const before = offset();
    hook.log.rows[0].height -= 24;
    addSeenLine(hook.log.rows[7]);
    hook.render();
    expect(offset()).toBe(before);
    hook.log.scrollTo(hook.log.top() - 100);
    hook.log.deliver();
    expect(offset()).toBe(before + 100);
  });

  // A shorter log clamps a reader who scrolled back onto the new end; that isn't following.
  it.each<[string, (hook: Followed) => void]>([
    ["the box grows", ({ log }) => (log.box = 300)],
    ["the rows rewrap shorter", ({ log }) => log.rows.forEach((one) => (one.height *= 0.8))],
    ["a tall message above goes", ({ log }) => log.rows.shift()],
  ])("keeps a reader who scrolled back on their row when %s", (_name, change) => {
    const hook = followLog(250, [row("tall", { height: 400 }), ...rows(4)]);
    hook.log.scrollTo(500); // 50 short of the end, on `r1`
    hook.log.deliver();
    hook.arrive(row("new"));
    const seen = hook.log.rows[2];
    const before = hook.log.offsetOf(seen);
    change(hook);
    hook.log.deliver();
    hook.render();
    expect(hook.log.offsetOf(seen)).toBe(before);
    expect(hook.count()).toBe(1);
  });

  it("keeps a reader at the end there as the box shrinks and grows back", () => {
    const hook = start();
    for (const box of [120, 250]) {
      hook.log.box = box;
      hook.log.deliver();
      expect(hook.log.distanceFromEnd()).toBe(0);
    }
  });

  it("jumps with the pill, clears the count and focuses the log without scrolling", () => {
    const hook = start();
    hook.log.scrollTo(0);
    hook.log.deliver();
    hook.arrive(row("new"));
    expect(hook.count()).toBe(1);
    hook.toEnd();
    expect(hook.log.distanceFromEnd()).toBe(0);
    expect(hook.count()).toBe(0);
    expect(hook.log.dom.focus).toHaveBeenCalledWith({ preventScroll: true });
  });

  it("follows the reader once the log is drawn, after an empty first read", () => {
    const log = fakeLog(250, []);
    const ref: { current: HTMLElement | null } = { current: null };
    let messages: { hash: string; mine: boolean; kind: MessageKind }[] = [];
    const render = mountHook(() => useLogScroll(ref, { messages, startAt: null, unread: null }));
    const draw = (added: FakeRow[]) => {
      log.rows.push(...added);
      messages = log.rows.map(({ hash }) => ({ hash, mine: false, kind: "chat" as const }));
      render();
    };
    draw([]);
    ref.current = log.dom;
    draw(rows(4));
    log.scrollTo(0);
    log.deliver();
    draw([row("new")]);
    expect(log.top()).toBe(0);
    expect(render().newCount).toBe(1);
  });
});
