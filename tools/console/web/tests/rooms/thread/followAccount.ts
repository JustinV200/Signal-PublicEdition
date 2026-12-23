// What the reader of a fake log should see, worked out from the steps taken on it and its row
// heights, never from the hook. `look` is called whenever the hook had a chance to look, and
// checks the position.
import { expect } from "vitest";
import { ROW_LEAD_PX } from "../../../src/rooms/thread/scroll/decideScroll";
import type { FakeRow, fakeLog } from "./fakeLog";

const SLACK = 8;

export function followAccount(log: ReturnType<typeof fakeLog>) {
  let known = new Set<string>();
  /** The rows in view and after, where the reader last saw them. */
  let screen: { hash: string; offset: number }[] = [];

  const heightFrom = (row: FakeRow) =>
    log.rows.slice(log.rows.indexOf(row)).reduce((sum, one) => sum + one.height, 0);
  const rowOf = (hash: string) => log.rows.find((row) => row.hash === hash);
  const remember = () => {
    known = new Set(log.rows.map((row) => row.hash));
    screen = log.rows
      .filter((row) => log.offsetOf(row) + row.height > 0)
      .map((row) => ({ hash: row.hash, offset: log.offsetOf(row) }));
  };

  /** Rows came for a follower, or one of them is yours. Returns the row the log goes to. */
  function arrive(added: FakeRow[]): FakeRow | null {
    const fits = heightFrom(added[0]) <= log.box;
    account.wantsEnd = fits;
    account.count = fits ? 0 : added.length - 1;
    return fits ? null : added[0];
  }

  function expectation() {
    // Following: they wanted the end. Being clamped onto it isn't that, and nor is an unfold.
    const isFollowing = !account.hasUnfolded && account.wantsEnd;
    let last = log.rows.length - 1;
    while (last >= 0 && !known.has(log.rows[last].hash)) last -= 1;
    const added = log.rows.slice(last + 1);
    let sentTo: FakeRow | null = null;
    // Yours is what you typed, not your agent's reply.
    const hasYours = added.some((row) => row.mine && row.kind !== "reply");
    if (added.length > 0 && (isFollowing || hasYours)) sentTo = arrive(added);
    else {
      account.wantsEnd = isFollowing;
      account.count = isFollowing ? 0 : account.count + added.length;
    }
    const held = screen.find((one) => rowOf(one.hash));
    // Holding their row still may leave them at the end.
    const distance = held ? heightFrom(rowOf(held.hash)!) + held.offset - log.box : Infinity;
    if (!sentTo && distance <= SLACK) account.wantsEnd = true;
    if (account.wantsEnd) account.count = 0;
    return { sentTo, held };
  }

  const account = {
    wantsEnd: true,
    count: 0,
    /** The reader unfolded something that the hook hasn't looked at yet. */
    hasUnfolded: false,
    /** The reader moved the log, by hand or by the pill. */
    moved() {
      account.wantsEnd = log.distanceFromEnd() <= SLACK;
      if (account.wantsEnd) account.count = 0;
      remember();
    },
    /** A hidden page or log isn't looked at: what came meanwhile is one change. */
    look(where: string) {
      if (log.isPageHidden || !log.isShown) return;
      const { sentTo, held } = expectation();
      if (account.wantsEnd) {
        expect(log.distanceFromEnd(), `${where}: at the end`).toBeLessThanOrEqual(SLACK);
      } else if (sentTo) {
        const landed = log.top() === 0 ? log.offsetOf(sentTo) : ROW_LEAD_PX;
        expect(log.offsetOf(sentTo), `${where}: first new row`).toBe(landed);
      } else if (held) {
        const row = rowOf(held.hash)!;
        // Unless the rows above it went and the browser can't scroll back past the top.
        const kept = Math.min(held.offset, log.offsetOf(row) + log.top());
        expect(log.offsetOf(row), `${where}: row held`).toBe(kept);
      }
      account.hasUnfolded = false;
      remember();
    },
  };
  remember();
  return account;
}
