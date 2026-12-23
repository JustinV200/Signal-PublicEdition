// Following the log, at random: a reader who scrolls, unfolds and presses the pill while
// messages, receipts, withdrawals, earlier pages, size changes and hidden pages happen around
// them, with scroll and resize events in either order. Every seed replays exactly.
import { afterEach, describe, expect, it, vi } from "vitest";
import type { FakeRow } from "./fakeLog";
import { followAccount } from "./followAccount";
import { dice, followLog } from "./followLog";

vi.mock("react", () => import("./fakeReact"));

const SEEDS = 300;
const STEPS = 60;
const SEEN_LINE = 24;

afterEach(() => vi.unstubAllGlobals());

function run(seed: number) {
  const roll = dice(seed);
  let made = 0;
  const row = (more: Partial<FakeRow> = {}): FakeRow => ({
    hash: `h${made++}`,
    height: 40 + roll(5) * 20,
    ...more,
  });
  const hook = followLog(
    400,
    Array.from({ length: 2 + roll(12) }, () => row()),
  );
  const { log } = hook;
  const account = followAccount(log);
  const pick = () => log.rows[roll(log.rows.length)];
  let where = `seed ${seed}`;

  /** A render, and the look that comes with it. */
  const draw = () => {
    hook.render();
    account.look(where);
  };
  const deliver = () => {
    log.deliver(roll(2) === 0);
    account.look(where);
    if (!log.isPageHidden && log.isShown) {
      expect(hook.count(), `${where}: count`).toBe(account.count);
    }
  };
  const add = (...added: FakeRow[]) => {
    log.rows.push(...added);
    draw();
  };
  const toggleSeen = (target: FakeRow, has: boolean) => {
    target.hasSeenLine = has;
    target.height += has ? SEEN_LINE : -SEEN_LINE;
  };

  const growSeen = () => {
    const target = pick();
    if (!target.hasSeenLine) toggleSeen(target, true);
    draw();
  };
  const earlierPage = () => {
    log.rows.unshift(...Array.from({ length: 1 + roll(3) }, () => row()));
    draw();
  };

  // What only adds to the log, and so may join a reader's step before its events.
  const growth: (() => void)[] = [
    () => add(row()),
    () => add(row({ height: log.box + 100 })),
    () => add(row({ mine: true, height: roll(3) === 0 ? log.box + 100 : 60 })),
    () => add(row({ mine: true, kind: "reply" })),
    () => add(...Array.from({ length: 2 + roll(8) }, () => row({ mine: roll(8) === 0 }))),
    growSeen,
    earlierPage,
  ];

  // Everything that happens to the log. A frame of its own delivers at once.
  const world: (() => void)[] = [
    ...growth,
    () => {
      const from = log.rows.find((one) => one.hasSeenLine);
      const to = pick();
      if (from && !to.hasSeenLine) {
        toggleSeen(from, false);
        toggleSeen(to, true);
      }
      draw();
    },
    () => {
      if (log.rows.length > 1) log.rows.splice(roll(log.rows.length), 1);
      draw();
    },
    () => {
      log.box = 250 + roll(6) * 50;
      deliver();
    },
    () => {
      log.isShown = !log.isShown;
      deliver();
    },
    () => {
      log.setPageHidden(!log.isPageHidden);
      account.look(where);
    },
  ];

  // Things the reader does, to what is drawn.
  const reader: (() => boolean | void)[] = [
    () => {
      if (log.top() < 20) return;
      const writes = log.writes;
      log.scrollTo(log.top() - 20 - roll(Math.min(log.top(), 600) - 19));
      account.moved();
      deliver();
      expect(log.writes, `${where}: a scroll writes nothing`).toBe(writes);
    },
    () => {
      const distance = log.distanceFromEnd();
      if (distance < 20) return;
      const writes = log.writes;
      // To the end, or clearly short of it.
      const left = distance < 40 || roll(2) === 0 ? 0 : 20 + roll(distance - 39);
      log.scrollTo(log.end() - left);
      account.moved();
      deliver();
      expect(log.writes, `${where}: a scroll writes nothing`).toBe(writes);
    },
    () => {
      const inView = log.rows.filter(
        (one) => log.offsetOf(one) < log.box && log.offsetOf(one) + one.height > 0,
      );
      const target = inView[roll(inView.length)];
      if (!target || target.unfolded) return;
      target.unfolded = 100 + roll(5) * 100;
      target.height += target.unfolded;
      account.hasUnfolded = true;
      return true; // Growth may join it before its events.
    },
    () => {
      const target = log.rows.find((one) => one.unfolded);
      if (!target) return;
      target.height -= target.unfolded!;
      target.unfolded = 0;
      return true;
    },
    () => {
      const target = pick();
      target.hasPopupOpen = !target.hasPopupOpen;
    },
    () => {
      hook.toEnd();
      account.wantsEnd = true;
      account.count = 0;
      account.moved();
      deliver();
    },
    () => {
      const writes = log.writes;
      draw();
      expect(log.writes, `${where}: an idle render writes nothing`).toBe(writes);
    },
  ];

  const happen = (step: () => void) => {
    const wasHidden = log.isPageHidden;
    const { reads, writes } = log;
    step();
    if (wasHidden && log.isPageHidden) {
      expect([log.reads, log.writes], `${where}: hidden page`).toEqual([reads, writes]);
    }
  };

  let pending = 0;
  for (let step = 0; step < STEPS; step += 1) {
    where = `seed ${seed} step ${step}`;
    const canRead = !log.isPageHidden && log.isShown;
    if (canRead && roll(5) < 2) {
      deliver(); // They act on what is drawn.
      pending = 0;
      if (reader[roll(reader.length)]()) {
        for (let joined = roll(3); joined > 0; joined -= 1) growth[roll(growth.length)]();
        deliver();
      }
      continue;
    }
    happen(world[roll(world.length)]);
    pending += 1;
    if (pending > roll(3)) {
      happen(deliver);
      pending = 0;
    }
  }
}

describe("following the log", () => {
  it(`holds its rules over ${SEEDS} random runs`, () => {
    for (let seed = 1; seed <= SEEDS; seed += 1) run(seed);
  });
});
