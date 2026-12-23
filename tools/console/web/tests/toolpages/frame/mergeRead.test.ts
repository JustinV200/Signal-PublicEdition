// A page read folds into what the frame holds part by part: a failed part keeps the
// last data and records why, an absent part is left alone, and a poll keeps the older
// activity rows "Show 20 more" fetched, unless it doesn't reach them.
import { describe, expect, it } from "vitest";
import type { ActivityPage, ActivityRow } from "../../../src/api";
import {
  appendOlder,
  EMPTY_SNAPSHOT,
  mergeRead,
} from "../../../src/toolpages/frame/data/mergeRead";
import type { ToolPageSnapshot } from "../../../src/toolpages/frame/data/mergeRead";
import { pollPartsFor } from "../../../src/toolpages/frame/data/pollParts";

const GOOD_VIEW = { ok: true, data: { n: 1 } } as const;
const row = (at: string) => ({ at, kind: "saved", text: at });
const poll = (prev: ToolPageSnapshot, data: ActivityPage) =>
  mergeRead(prev, { activity: { ok: true, data } }, 1);
const times = (snapshot: ToolPageSnapshot) => snapshot.activity.data?.rows.map((r) => r.at);

/** The server's paging (newest first; a page takes every row sharing its last time). */
function pageOf(log: ActivityRow[], before?: string): ActivityPage {
  const rows = log.filter((r) => before === undefined || r.at < before);
  let end = 20;
  while (end < rows.length && rows[end].at === rows[end - 1].at) end += 1;
  return { rows: rows.slice(0, end), more: rows.length > end };
}

/** A repeatable random number in [0, 1) (mulberry32). */
function seeded(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state);
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
  };
}

/** New rows, polls and "Show 20 more" presses in any order, then paging to the end. */
function playSeed(seed: number): { shown: string[]; logged: string[] } {
  const random = seeded(seed);
  let log: ActivityRow[] = [];
  let snapshot = EMPTY_SNAPSHOT;
  let time = 0;
  let made = 0;
  let loading: { before: string; page: ActivityPage } | null = null;
  const refresh = () => (snapshot = poll(snapshot, pageOf(log)));
  const press = () => {
    const before = snapshot.activity.data?.rows.at(-1)?.at;
    if (snapshot.activity.data?.more && before) loading = { before, page: pageOf(log, before) };
  };
  const arrive = () => {
    if (loading) snapshot = appendOlder(snapshot, loading.page, loading.before);
    loading = null;
  };
  for (let step = 0; step < 60; step += 1) {
    const choice = random();
    if (choice < 0.3) {
      for (let left = Math.floor(random() * 45); left > 0; left -= 1) {
        if (random() < 0.7) time += 1; // else it shares the last row's time
        const text = String((made += 1));
        log = [{ at: String(time).padStart(6, "0"), kind: "saved", text }, ...log];
      }
    } else if (choice < 0.55) refresh();
    else if (choice < 0.75) press();
    else arrive();
  }
  arrive();
  refresh();
  while (snapshot.activity.data?.more) {
    press();
    arrive();
  }
  refresh();
  return {
    shown: snapshot.activity.data?.rows.map((r) => r.text) ?? [],
    logged: log.map((r) => r.text),
  };
}

describe("mergeRead", () => {
  it("keeps the last data when a part fails and leaves absent parts alone", () => {
    const first = mergeRead(EMPTY_SNAPSHOT, { view: GOOD_VIEW }, 100);
    expect(first.view).toEqual({ data: { n: 1 }, error: null, at: 100 });
    const failed = mergeRead(
      first,
      { view: { ok: false, error: { error: "down", fix: "", command: "" } } },
      200,
    );
    expect(failed.view).toMatchObject({ data: { n: 1 }, at: 100, error: { error: "down" } });
    expect(failed.status).toBe(first.status);
    const recovered = mergeRead(failed, { view: { ok: true, data: { n: 2 } } }, 300);
    expect(recovered.view).toEqual({ data: { n: 2 }, error: null, at: 300 });
  });

  it("keeps older activity rows a poll's newest 20 don't cover", () => {
    const held = mergeRead(
      EMPTY_SNAPSHOT,
      { activity: { ok: true, data: { rows: [row("3"), row("2"), row("1")], more: false } } },
      1,
    );
    const polled = mergeRead(
      held,
      { activity: { ok: true, data: { rows: [row("4"), row("3")], more: true } } },
      2,
    );
    expect(polled.activity.data?.rows.map((r) => r.at)).toEqual(["4", "3", "2", "1"]);
    expect(polled.activity.data?.more).toBe(false);
  });

  it("replaces the held rows when a poll doesn't reach them", () => {
    const held = poll(EMPTY_SNAPSHOT, {
      rows: ["05", "04", "03", "02", "01"].map(row),
      more: false,
    });
    const newest = Array.from({ length: 20 }, (_, index) => row(String(60 - index)));
    const polled = poll(held, { rows: newest, more: true });
    expect(times(polled)).toEqual(newest.map((r) => r.at));
    expect(polled.activity.data?.more).toBe(true);
  });

  it("drops an older page when the oldest held row changed while it loaded", () => {
    const held = poll(EMPTY_SNAPSHOT, { rows: [row("30"), row("29")], more: true });
    const replaced = poll(held, { rows: [row("60"), row("59")], more: true });
    const older: ActivityPage = { rows: [row("28")], more: false };
    expect(appendOlder(replaced, older, "29")).toBe(replaced);
    expect(times(appendOlder(held, older, "29"))).toEqual(["30", "29", "28"]);
  });

  it.each(Array.from({ length: 200 }, (_, seed) => seed + 1))(
    "shows every row once after paging to the end (seed %i)",
    (seed) => {
      const { shown, logged } = playSeed(seed);
      expect(shown).toEqual(logged);
    },
  );
});

describe("pollPartsFor", () => {
  it.each([
    ["poll", undefined, ["view", "activity"]],
    ["events", undefined, ["activity"]],
    ["events", true, ["view", "activity"]],
  ] as const)("%s page (pollsView %s) polls %j", (refresh, pollsView, parts) => {
    expect(pollPartsFor({ refresh, pollsView })).toEqual(parts);
  });
});
