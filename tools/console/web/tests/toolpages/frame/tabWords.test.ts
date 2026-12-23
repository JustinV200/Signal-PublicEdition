// A tab's words come from the page's own tabWords over the data the frame holds:
// a poll page needs view data (after a failed read it keeps the last words, marked `?`);
// an events page reads the shell's store state.
import { describe, expect, it } from "vitest";
import type { AppState } from "../../../src/state";
import type { AnyToolPage } from "../../../src/toolpages";
import { EMPTY_SNAPSHOT } from "../../../src/toolpages/frame/data/mergeRead";
import type { ToolPageSnapshot } from "../../../src/toolpages/frame/data/mergeRead";
import { tabWordsFor } from "../../../src/toolpages/frame/data/useToolTabWords";

const APP = { marker: "app" } as unknown as AppState;

const page = (refresh: "poll" | "events", tabWords: (data: never) => string) =>
  ({ refresh, tabWords }) as unknown as AnyToolPage;
const POLL = page("poll", (data: { pct: number }) => `${data.pct}%`);
const EVENTS = page("events", (data: { app: AppState; read: unknown }) =>
  data.app === APP ? `read ${String(data.read)}` : "wrong app",
);

function withView(view: Partial<ToolPageSnapshot["view"]>): ToolPageSnapshot {
  return { ...EMPTY_SNAPSHOT, view: { ...EMPTY_SNAPSHOT.view, ...view } };
}

const FAILED = { error: "x", fix: "", command: "" };
const SAYS = page("poll", (data: { words: string }) => data.words);
const stale = (words: string) => withView({ data: { words }, error: FAILED, at: 1 });

describe("tabWordsFor", () => {
  it.each([
    ["no data yet", POLL, withView({}), ""],
    ["good data", POLL, withView({ data: { pct: 42 }, at: 1 }), "42%"],
    ["never read", POLL, withView({ error: FAILED }), ""],
    ["last read failed", POLL, withView({ data: { pct: 42 }, error: FAILED }), "? 42%"],
    ["failed with nothing to say before", SAYS, stale(""), "? couldn't check"],
    ["failed with words already unsure", SAYS, stale("? votes"), "? votes"],
    ["an events page reads the store", EVENTS, withView({ data: 7 }), "read 7"],
  ] as const)("%s", (_, tabPage, snapshot, words) => {
    expect(tabWordsFor(tabPage, snapshot, APP)).toBe(words);
  });
});
