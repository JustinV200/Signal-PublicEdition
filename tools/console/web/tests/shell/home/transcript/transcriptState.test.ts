// The transcript view's page merging: `Show earlier` goes in front and the kept entries are
// capped when newer pages come in, with the cut remembered so older steps can be read again.
import { describe, expect, it } from "vitest";
import type { TranscriptEntry, TranscriptPage } from "../../../../src/api";
import {
  appendPage,
  fromFirstPage,
  MAX_KEPT_ENTRIES,
  prependPage,
} from "../../../../src/shell/home/transcript/transcriptState";

const entry = (offset: number): TranscriptEntry => ({ kind: "text", text: "", at: "", offset });
const page = (offsets: number[], extra: Partial<TranscriptPage> = {}): TranscriptPage => ({
  found: true,
  kind: "k",
  description: "d",
  finished: false,
  size: 10_000_000,
  start: offsets[0] ?? 0,
  end: (offsets.at(-1) ?? 0) + 1,
  hasEarlier: true,
  prompt: null,
  entries: offsets.map(entry),
  ...extra,
});

describe("transcript view", () => {
  it("show earlier puts the older page in front and takes its start and has-earlier", () => {
    const view = fromFirstPage(page([100, 101]));
    const next = prependPage(view, page([10, 11], { hasEarlier: false }));
    expect(next.entries.map((e) => e.offset)).toEqual([10, 11, 100, 101]);
    expect(next).toMatchObject({ start: 10, hasEarlier: false, tailCount: 2 });
  });

  it("drops the oldest entries past the cap and says there is more before", () => {
    const first = fromFirstPage(
      page(
        Array.from({ length: MAX_KEPT_ENTRIES }, (_, i) => i),
        { hasEarlier: false },
      ),
    );
    const next = appendPage(first, page([5000, 5001, 5002]));
    expect(next.entries).toHaveLength(MAX_KEPT_ENTRIES);
    expect(next.entries[0]?.offset).toBe(3);
    expect(next).toMatchObject({ hasEarlier: true, start: 3, end: 5003 });
  });

  it("never cuts a log line in two: siblings of the last dropped entry go too", () => {
    const offsets = Array.from({ length: MAX_KEPT_ENTRIES }, (_, i) => (i < 2 ? 0 : i));
    const first = fromFirstPage(page(offsets, { hasEarlier: false }));
    const next = appendPage(first, page([9000])); // drops 1; its sibling at offset 0 goes too
    expect(next.entries[0]?.offset).toBe(2);
    expect(next.entries).toHaveLength(MAX_KEPT_ENTRIES - 1);
    expect(next.start).toBe(2);
  });
});
