// Reading a review: in turns it gives what reading at once gives, and the page drawn from a
// reading never reads a file's text, however hostile the files are.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { Review, ReviewFile } from "../../../../src/api/skills";
import { drawMore, PAGE_VIEW, startDrawing } from "../../../../src/skills/review/code/codeText";
import { Kept } from "../../../../src/skills/review/reading/kept";
import { readInTurns, readReview } from "../../../../src/skills/review/reading/readReview";
import type { Reading } from "../../../../src/skills/review/reading/readReview";
import { approveOff } from "../../../../src/skills/review/reviewModel";
import type { ApproveStatus } from "../../../../src/skills/review/reviewModel";
import { ReviewPage } from "../../../../src/skills/review/ReviewScreen";
import { binaryCount, notShownCount } from "../../../../src/skills/review/warnings";

/** Characters of file text handed out, by any read of a file's `text` or a diff's. */
let charsRead = 0;
function counted<T extends object>(target: T, key: keyof T & string, text: string): T {
  return Object.defineProperty(target, key, {
    enumerable: true,
    configurable: true,
    get: () => {
      charsRead += text.length;
      return text;
    },
  });
}

/** A re-import of `count` files, each 40 blank lines and then `tail`. */
function hostile(count: number, tail: string, digest = "d1"): Review {
  const text = "\n".repeat(40) + tail;
  const files = Array.from({ length: count }, (_, index) => {
    const path = index ? `f${String(index).padStart(3, "0")}` : "SKILL.md";
    const file = { path, size: text.length, sha256: path, binary: false } as ReviewFile;
    return counted(file, "text", text);
  });
  // Every other file has no diff, so its block draws the file itself.
  const changed = files
    .filter((_file, index) => index % 2 === 0)
    .map((file) =>
      counted({ path: file.path, diff: "" }, "diff", `--- installed\n+++ import\n+${tail}\n`),
    );
  return {
    name: "n",
    source: "s",
    digest,
    fileCount: count,
    totalBytes: 1,
    files,
    diff: { added: [], removed: [], changed },
    diffError: "",
  };
}

function render(review: Review, reading: Reading | null, status: ApproveStatus = IDLE): string {
  const changed = review.digest === "d2" ? ["SKILL.md"] : null;
  return renderToStaticMarkup(
    <ReviewPage
      view={{ review, status, changed, wasDigest: null, isUnread: false }}
      reading={reading}
      isRenamed={false}
      onApprove={vi.fn()}
      onRead={vi.fn()}
      onBack={vi.fn()}
      onRemove={vi.fn()}
    />,
  );
}
const IDLE: ApproveStatus = { kind: "idle" };

describe("the review page", () => {
  it.each([
    [125, "\u{1F469}\u200D".repeat(6000)],
    [125, "\u{1F3F4}\u{E0067}".repeat(5000)],
    [300, "\x01".repeat(16_000)],
  ])("draws %i hostile files without reading their text", { timeout: 30_000 }, (count, tail) => {
    const review = hostile(count, tail);
    const newer = hostile(count, tail, "d2");
    const [reading, newReading] = [readReview(review), readReview(newer)];
    // The page draws from the reading's own copy of a diff, so reads of that count too.
    for (const row of [...reading.rows, ...newReading.rows]) {
      if (row.diffText !== null) counted(row, "diffText", row.diffText);
    }
    charsRead = 0;
    // On open, when the reading lands, on Approve, and on a "changed" reply.
    expect(render(review, null)).toContain("Checking for hidden characters…");
    expect(render(review, reading)).toContain("Not shown yet");
    render(review, reading, { kind: "waiting" });
    render(newer, null);
    render(newer, newReading);
    expect(charsRead).toBe(0);
    const drawn = reading.rows.flatMap((row) => row.first?.lines ?? []);
    expect(drawn.length).toBeLessThanOrEqual(PAGE_VIEW.lines);
    expect(drawn.join("").length).toBeLessThanOrEqual(PAGE_VIEW.chars);
  });

  it("holds Approve until the files are read", () => {
    const review = hostile(1, "a");
    expect(render(review, null)).toMatch(/<button[^>]*disabled=""[^>]*>Approve and replace/);
    expect(render(review, readReview(review))).not.toContain('disabled=""');
  });
});

describe("the keys a reading holds", () => {
  const file = (path: string, text: string | null, binary = false): ReviewFile => ({
    path,
    size: 1,
    sha256: path,
    binary,
    text,
  });
  const main = file("SKILL.md", "---\nhooks:\n---\nnew body\n");
  const other = file("A.md", "no settings\n");
  const changed = [{ path: "SKILL.md", diff: "@@ -1 +1 @@\n-old body\n+new body\n" }];
  const reimport = { added: [], removed: [], changed };
  const blocked = "SKILL.md's keys can't all be shown (see above).";

  it.each([
    ["another file listed first", [other, main], null, ["hooks"], undefined],
    ["no SKILL.md", [other], null, "blocked", blocked],
    ["a binary SKILL.md", [other, file("SKILL.md", null, true)], null, "blocked", blocked],
    ["a re-import with a diff", [other, main], reimport, ["hooks"], undefined],
  ])("come from SKILL.md itself: %s", (_case, files, diff, keys, off) => {
    const reading = readReview({ ...hostile(1, ""), files, diff });
    const found = reading.keys;
    expect(found.kind === "shown" ? found.keys.map(({ key }) => key) : found.kind).toEqual(keys);
    expect(approveOff(reading)).toBe(off);
  });
});

describe("readInTurns", () => {
  it("gives what reading at once gives, in several turns, and nothing after a cancel", () => {
    vi.useFakeTimers();
    const review = hostile(5, "a\u200B".repeat(60_000));
    const done = vi.fn();
    readInTurns(review, done);
    const cancelled = vi.fn();
    readInTurns(review, cancelled)();
    vi.advanceTimersToNextTimer();
    expect(done).not.toHaveBeenCalled();
    vi.runAllTimers();
    expect(done).toHaveBeenCalledExactlyOnceWith(readReview(review));
    expect(cancelled).not.toHaveBeenCalled();
    vi.useRealTimers();
  });

  it("answers failed, once, when a file can't be read", () => {
    vi.useFakeTimers();
    const review = hostile(2, "a");
    Object.defineProperty(review.files[1], "text", {
      get: () => {
        throw new Error("unreadable");
      },
    });
    const done = vi.fn();
    readInTurns(review, done);
    vi.runAllTimers();
    expect(done).toHaveBeenCalledExactlyOnceWith("failed");
    vi.useRealTimers();
  });
});

describe("Kept", () => {
  const owner = { digest: "d" };
  it.each([
    ["its owner", owner, 1],
    ["a look-alike of its owner", { digest: "d" }, null],
  ])("hands its value to %s only", (_case, asker, value) => {
    expect(new Kept(owner, 1).for(asker)).toBe(value);
  });
});

describe("the count of files not shown", () => {
  const text = "x\n".repeat(60);
  const long = { path: "long.txt", size: 120, sha256: "l", binary: false, text };
  const main = { path: "SKILL.md", size: 2, sha256: "m", binary: false, text: "x\n" };
  const binary = { path: "m.bin", size: 2, sha256: "b", binary: true, text: null };
  const reading = readReview({ ...hostile(1, ""), files: [main, long, binary], diff: null });
  const at = reading.rows.findIndex((row) => row.row.path === "long.txt");
  const part = startDrawing(text);

  it.each([
    ["a file cut at its first view", undefined, 1],
    ["drawn on but not to the end", part, 1],
    ["drawn to the end", drawMore(text, part), 0],
  ])("counts %s, and the binary file apart", (_case, whole, count) => {
    const asked = new Map(whole ? [[at, { isWhole: false, whole }]] : []);
    expect(notShownCount(reading, asked)).toBe(count);
    expect(binaryCount(reading)).toBe(1);
  });
});
