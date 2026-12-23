// The hook's part of read marks: nothing is sent while the page is hidden or not focused.
import { afterEach, expect, it, vi } from "vitest";
import type { RoomMessage } from "../../../src/api/rooms";
import { useReadMarks } from "../../../src/rooms/thread/read/useReadMarks";
import { mountHook } from "./fakeReact";

const markRead = vi.hoisted(() => vi.fn(async () => ({ kind: "done" })));
vi.mock("react", () => import("./fakeReact"));
vi.mock("../../../src/api/rooms", () => ({ markRead }));
vi.mock("../../../src/state", () => ({ useStore: () => ({ dispatch: () => {} }) }));

afterEach(() => vi.unstubAllGlobals());

it("sends what is on screen only once the page is visible and focused", () => {
  const page = { visibilityState: "hidden", isFocused: true };
  const listeners = new Map<string, () => void>();
  const listen = {
    addEventListener: (name: string, listener: () => void) => listeners.set(name, listener),
    removeEventListener: () => {},
  };
  vi.stubGlobal("window", listen);
  vi.stubGlobal("document", {
    ...listen,
    get visibilityState() {
      return page.visibilityState;
    },
    hasFocus: () => page.isFocused,
    documentElement: { style: { getPropertyValue: () => "59px" } },
  });
  const end = { dataset: { end: "a" } };
  let margin: string | undefined;
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      constructor(
        private callback: (entries: object[]) => void,
        options?: { rootMargin?: string },
      ) {
        margin = options?.rootMargin;
      }
      observe(target: object) {
        this.callback([{ target, isIntersecting: true }]);
      }
      disconnect() {}
    },
  );
  const ref = { current: { querySelectorAll: () => [end] } as unknown as HTMLElement };
  const messages = [{ hash: "a", mine: false, text: "hi" } as RoomMessage];
  mountHook(() => useReadMarks(ref, { room: "r", thread: "chat", messages, unread: 1 }))();
  // What the console's chat bar covers counts as off screen.
  expect(margin).toBe("0px 0px -59px 0px");
  page.visibilityState = "visible";
  page.isFocused = false;
  listeners.get("visibilitychange")?.();
  expect(markRead).not.toHaveBeenCalled();
  page.isFocused = true;
  listeners.get("focus")?.();
  expect(markRead).toHaveBeenCalledWith("r", "chat", "a");
});
