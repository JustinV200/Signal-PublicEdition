// A simulated thread log for useLogScroll: rows of given heights in a box that scrolls. Like a
// browser, it clamps the scroll position only when layout is read or events are delivered, and
// holds at most one scroll and one resize event until the test delivers them.
import { vi } from "vitest";
import type { MessageKind } from "../../../src/api/rooms";

export interface FakeRow {
  hash: string;
  height: number;
  mine?: boolean;
  kind?: MessageKind;
  /** How much of the height is unfolded text. */
  unfolded?: number;
  hasPopupOpen?: boolean;
  hasSeenLine?: boolean;
}

export function fakeLog(boxHeight: number, rows: FakeRow[]) {
  const listeners = new Map<string, Set<() => void>>();
  const pageListeners = new Set<() => void>();
  const observers = new Set<() => void>();
  const elements = new Map<string, object>();
  let top = 0;
  let hasScrolled = false;
  let sizes = "";

  const total = () => log.rows.reduce((sum, row) => sum + row.height, 0);
  const end = () => Math.max(0, total() - log.box);
  /** The row's top against the view's, as the reader sees it. */
  const offsetOf = (row: FakeRow) =>
    log.rows.slice(0, log.rows.indexOf(row)).reduce((sum, one) => sum + one.height, 0) - top;
  const moveTo = (value: number) => {
    const next = Math.max(0, Math.min(value, end()));
    if (next !== top) hasScrolled = true;
    top = next;
  };
  const layout = () => {
    if (log.isShown) moveTo(top);
  };
  /** One element per key for as long as the log lives, as a DOM node is. */
  const element = <T extends object>(key: string, make: () => T) => {
    if (!elements.has(key)) elements.set(key, make());
    return elements.get(key) as T;
  };

  const rowElement = (row: FakeRow) =>
    element(`row ${row.hash}`, () => ({
      dataset: { hash: row.hash },
      getBoundingClientRect() {
        log.reads += 1;
        layout();
        const found = log.rows.find((one) => one.hash === row.hash);
        if (!log.isShown || !found) return { top: 0, bottom: 0 };
        return { top: offsetOf(found), bottom: offsetOf(found) + found.height };
      },
    }));

  /** The buttons that are `aria-expanded="true"`, less what the selector leaves out. */
  const expanded = (selector: string) =>
    log.rows.flatMap((row) => {
      const found = row.unfolded ? [element(`fold ${row.hash}`, () => ({}))] : [];
      const isPopupLeftOut = selector.includes(":not([aria-haspopup])");
      if (row.hasPopupOpen && !isPopupLeftOut) found.push(element(`popup ${row.hash}`, () => ({})));
      return found;
    });

  const dom = {
    firstElementChild: {},
    get clientHeight() {
      log.reads += 1;
      layout();
      return log.isShown ? log.box : 0;
    },
    get scrollHeight() {
      log.reads += 1;
      layout();
      return log.isShown ? Math.max(total(), log.box) : 0;
    },
    // Hidden (`display: none`), a browser reads 0 and ignores a write.
    get scrollTop() {
      log.reads += 1;
      layout();
      return log.isShown ? top : 0;
    },
    set scrollTop(value: number) {
      log.writes += 1;
      if (log.isShown) moveTo(value);
    },
    querySelectorAll: (selector: string) =>
      selector === "[data-hash]" ? log.rows.map(rowElement) : expanded(selector),
    getBoundingClientRect: () => ({ top: 0 }),
    addEventListener: (name: string, listener: () => void) =>
      listeners.set(name, (listeners.get(name) ?? new Set()).add(listener)),
    removeEventListener: (name: string, listener: () => void) =>
      listeners.get(name)?.delete(listener),
    focus: vi.fn(),
  };

  const log = {
    rows,
    box: boxHeight,
    isShown: true,
    isPageHidden: false,
    reads: 0,
    writes: 0,
    dom: dom as unknown as HTMLElement,
    end,
    offsetOf,
    top: () => top,
    distanceFromEnd: () => end() - top,
    /** The reader moves the log; the event waits for `deliver`. */
    scrollTo: (value: number) => moveTo(value),
    /** The browser lays out and sends what is waiting, scroll or resize first. */
    deliver(isScrollFirst = true) {
      // A hidden page isn't rendered: nothing is laid out or sent until it returns.
      if (log.isPageHidden) return;
      do {
        layout();
        const next = log.isShown ? `${log.box} ${total()}` : "hidden";
        const scroll = hasScrolled ? [...(listeners.get("scroll") ?? [])] : [];
        const resize = next === sizes ? [] : [...observers];
        hasScrolled = false;
        sizes = next;
        const events = isScrollFirst ? [...scroll, ...resize] : [...resize, ...scroll];
        events.forEach((listener) => listener());
      } while (hasScrolled);
    },
    setPageHidden(isHidden: boolean) {
      log.isPageHidden = isHidden;
      pageListeners.forEach((listener) => listener());
    },
  };

  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(private callback: () => void) {}
      observe() {
        observers.add(this.callback);
      }
      disconnect() {
        observers.delete(this.callback);
      }
    },
  );
  vi.stubGlobal("document", {
    get hidden() {
      return log.isPageHidden;
    },
    addEventListener: (_name: string, listener: () => void) => pageListeners.add(listener),
    removeEventListener: (_name: string, listener: () => void) => pageListeners.delete(listener),
  });
  return log;
}
