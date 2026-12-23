// The rule under a room skill's Approve, over random skills that change while the page is open:
// what is sent is the review on screen, and every line of it has been drawn.
import { describe, expect, it } from "vitest";
import type { RoomSkillReview } from "../../../../../src/api/rooms";
import { startDrawing } from "../../../../../src/skills/review/code/codeText";
import { drawNext } from "../../../../../src/skills/review/reading/drawing";
import { readReview } from "../../../../../src/skills/review/reading/readReview";
import { drawnFor } from "../../../../../src/skills/review/reviewModel";
import type { Asked } from "../../../../../src/skills/review/reviewModel";
import { notShownCount } from "../../../../../src/skills/review/warnings";
import { approveBlock } from "../../../../../src/toolpages/comms/rooms/settings/skills/approveBlock";

const SEEDS = 200;
const STEPS = 25;

/** mulberry32: a seed replays its whole run. */
function random(seed: number) {
  let state = seed;
  return (below: number) => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return (((t ^ (t >>> 14)) >>> 0) % below) | 0;
  };
}

const lines = (count: number, tag = "x") => `${tag}\n`.repeat(count);

function review(digest: string, texts: (string | null)[]): RoomSkillReview {
  const files = texts.map((text, index) => ({
    path: index === 0 ? "SKILL.md" : `f${index}.txt`,
    size: text?.length ?? 0,
    sha256: `${digest}-${index}`,
    binary: false,
    text,
    note: null,
  }));
  return {
    name: "s",
    source: "room r",
    digest,
    fileCount: files.length,
    totalBytes: 0,
    files,
    diff: null,
    diffError: "",
  };
}

function open(shown: RoomSkillReview) {
  return {
    review: shown,
    reading: readReview(shown),
    asked: new Map<number, Asked>() as ReadonlyMap<number, Asked>,
    isSettled: false,
  };
}

/** Every file's own text is on the page to its end. */
function isAllDrawn({ reading, asked }: ReturnType<typeof open>): boolean {
  return reading.rows.every((row, index) => {
    const { drawn } = drawnFor(row, asked.get(index) ?? { isWhole: false });
    return drawn !== null && drawn.at >= (row.row.file?.text ?? "").length;
  });
}

function run(seed: number): number {
  const pick = random(seed);
  const sizes = [1, 30, 200, 2500];
  const texts = () => Array.from({ length: 1 + pick(5) }, () => lines(sizes[pick(sizes.length)]));
  let version = 0;
  let server = review("v0", texts());
  let page = open(server);
  let approvals = 0;
  for (let step = 0; step < STEPS; step += 1) {
    const action = pick(7);
    if (action === 0) page = open(server);
    if (action === 1) page = { ...page, asked: drawNext(page.reading, page.asked) };
    if (action === 2) {
      const index = pick(page.review.files.length);
      const whole = startDrawing(page.review.files[index].text ?? "");
      page = { ...page, asked: new Map(page.asked).set(index, { isWhole: true, whole }) };
    }
    if (action === 3) page = { ...page, isSettled: true };
    if (action === 4) server = review(`v${(version += 1)}`, texts());
    if (action >= 5) {
      if (approveBlock(page.review, page.reading, page.asked, page.isSettled)) continue;
      expect(page.isSettled, `seed ${seed}`).toBe(true);
      expect(isAllDrawn(page), `seed ${seed} step ${step}`).toBe(true);
      // The server takes only the digest it has; otherwise its new review replaces ours.
      if (page.review.digest === server.digest) approvals += 1;
      else page = open(server);
    }
  }
  return approvals;
}

describe("approving a room skill", () => {
  it("never passes with a line undrawn, over random runs", () => {
    let approvals = 0;
    for (let seed = 1; seed <= SEEDS; seed += 1) approvals += run(seed);
    expect(approvals).toBeGreaterThan(SEEDS / 4);
  });

  it.each<[string, number, number, number]>([
    ["290 files of 45 lines", 290, 45, 2],
    ["60 files of 100 lines", 60, 100, 1],
  ])("%s take %i clicks of Show the rest", (_name, files, each, clicks) => {
    const shown = review(
      "d",
      Array.from({ length: files }, () => lines(each)),
    );
    const page = open(shown);
    let asked = page.asked;
    for (let click = 0; click < clicks; click += 1) {
      expect(approveBlock(shown, page.reading, asked, true)?.words).toMatch(/shown to the end/);
      asked = drawNext(page.reading, asked);
    }
    expect(notShownCount(page.reading, asked)).toBe(0);
    expect(approveBlock(shown, page.reading, asked, true)).toBeNull();
  });

  it.each<[string, RoomSkillReview, RegExp]>([
    ["an incomplete review", { ...review("d", ["a"]), digest: "" }, /isn't complete/],
    ["a text file without its text", review("d", ["a", null]), /1 file's text is missing/],
  ])("has no Approve at all for %s", (_name, shown, words) => {
    const block = approveBlock(shown, null, new Map(), true);
    expect(block?.isFinal).toBe(true);
    expect(block?.words).toMatch(words);
  });
});
