// useLogScroll mounted on a fake log, as ThreadLog mounts it. The test file swaps React for
// fakeReact.
import { useLogScroll } from "../../../src/rooms/thread/scroll/useLogScroll";
import { fakeLog } from "./fakeLog";
import type { FakeRow } from "./fakeLog";
import { mountHook } from "./fakeReact";

const asMessage = (row: FakeRow) => ({
  hash: row.hash,
  mine: row.mine ?? false,
  kind: row.kind ?? "chat",
});

/** Mounts the hook on a log `box` high and delivers the first events. */
export function followLog(box: number, rows: FakeRow[]) {
  const log = fakeLog(box, rows);
  const ref = { current: log.dom };
  let key = "";
  let messages: ReturnType<typeof asMessage>[] = [];
  // As the store does it: a new array only when the messages change.
  const read = () => {
    const next = log.rows.map((row) => row.hash).join();
    if (next !== key) messages = log.rows.map(asMessage);
    key = next;
    return messages;
  };
  const render = mountHook(() =>
    useLogScroll(ref, { messages: read(), startAt: null, unread: null }),
  );
  render();
  log.deliver();
  return {
    log,
    render: () => void render(),
    /** The pill's count. It takes two renders, each of them a look. */
    count: () => {
      render();
      return render().newCount;
    },
    toEnd: () => render().toEnd(),
    /** New rows, the render that draws them, and the events that follow. */
    arrive(...added: FakeRow[]) {
      log.rows.push(...added);
      render();
      log.deliver();
    },
  };
}

export type Followed = ReturnType<typeof followLog>;

export const row = (hash: string, more: Partial<FakeRow> = {}): FakeRow => ({
  hash,
  height: 100,
  ...more,
});
export const rows = (count: number, name = "r") =>
  Array.from({ length: count }, (_, i) => row(`${name}${i}`));

/** A log 250 high holding rows of 100, at its end. */
export const start = (count = 4) => followLog(250, rows(count));

/** mulberry32: a number in [0, n). */
export function dice(seed: number) {
  let state = seed;
  return (n: number) => {
    state = (state + 0x6d2b79f5) | 0;
    let mixed = Math.imul(state ^ (state >>> 15), state | 1);
    mixed ^= mixed + Math.imul(mixed ^ (mixed >>> 7), mixed | 61);
    return Math.floor((((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296) * n);
  };
}
