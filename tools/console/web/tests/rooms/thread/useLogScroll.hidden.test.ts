// A hidden page isn't looked at, and what came meanwhile is one arrival when it returns.
import { afterEach, describe, expect, it, vi } from "vitest";
import { row, rows, start } from "./followLog";
import type { Followed } from "./followLog";

vi.mock("react", () => import("./fakeReact"));
afterEach(() => vi.unstubAllGlobals());

/** Everything here happens while the page is hidden, then it returns. */
function away(hook: Followed, happen: () => void) {
  hook.log.setPageHidden(true);
  happen();
  hook.log.deliver();
  hook.log.setPageHidden(false);
}

describe("useLogScroll on a hidden page", () => {
  it("looks on return though nothing changes size", () => {
    const hook = start();
    away(hook, () => hook.arrive(row("new")));
    expect(hook.log.distanceFromEnd()).toBe(0);
  });

  it("is at the end after the working line went and then a reply came", () => {
    const hook = start();
    away(hook, () => {
      hook.log.rows[3].height = 40;
      hook.render();
      hook.arrive(row("reply", { kind: "reply" }));
    });
    expect(hook.log.distanceFromEnd()).toBe(0);
  });

  it("starts at the first new one when what came doesn't fit", () => {
    const hook = start();
    away(hook, () => hook.arrive(...rows(30, "new")));
    expect(hook.log.offsetOf(hook.log.rows[4])).toBe(64);
    expect(hook.count()).toBe(29);
  });

  it("keeps a reader further up on their row and counts all of it", () => {
    const hook = start();
    hook.log.scrollTo(50);
    hook.log.deliver();
    away(hook, () => hook.arrive(...rows(30, "new")));
    expect(hook.log.top()).toBe(50);
    expect(hook.count()).toBe(30);
  });
});
