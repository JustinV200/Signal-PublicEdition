// The review screen's rules: file order and change words, what a "changed" reply does to
// the screen, and what the Approve button says.
import { describe, expect, it, vi } from "vitest";
import type { Review, ReviewFile } from "../../../src/api/skills";
import {
  applyApproveResult,
  approveLabel,
  approveOff,
  cutName,
  drawnFor,
  fileRows,
  hiddenWords,
  markRead,
  readAndHold,
  READ_HOLD_MS,
  releaseLater,
  sendApproval,
  textFor,
} from "../../../src/skills/review/reviewModel";
import type { Reading } from "../../../src/skills/review/reading/readReview";
import { skillKeys } from "../../../src/skills/review/reading/skillKeys";
import type { SkillKeys } from "../../../src/skills/review/reading/skillKeys";
import type { ApproveView } from "../../../src/skills/review/reviewModel";

function file(path: string, sha256 = path): ReviewFile {
  return { path, size: 3, sha256, binary: false, text: "abc" };
}
function review(files: ReviewFile[], digest = "d1", diff: Review["diff"] = null): Review {
  return {
    name: "n",
    source: "s",
    digest,
    fileCount: files.length,
    totalBytes: 9,
    files,
    diff,
    diffError: "",
  };
}

describe("fileRows", () => {
  it("puts SKILL.md first and marks re-import changes", () => {
    const files = [file("b.py"), file("SKILL.md"), file("a.md"), file("c.md")];
    const diff = {
      added: ["a.md"],
      removed: ["old.txt"],
      changed: [{ path: "SKILL.md", diff: "-x\n+y" }],
    };
    const rows = fileRows(review(files, "d1", diff));
    expect(rows.map((row) => [row.path, row.change])).toEqual([
      ["SKILL.md", "changed"],
      ["a.md", "new"],
      ["b.py", "same"],
      ["c.md", "same"],
      ["old.txt", "removed"],
    ]);
    expect(rows[0].diff).toBe("-x\n+y");
    expect(fileRows(review(files)).every((row) => row.change === "")).toBe(true);
  });
});

describe("drawnFor", () => {
  const drawing = (name: string) => ({ lines: [name], at: 1, total: 1, lineLeft: 0, more: null });
  const [first, diff, whole] = ["first", "diff", "whole"].map(drawing);
  // A row with no diff shows its whole text, whatever was asked of an earlier view of it.
  it.each([
    ["opens on the diff", "-x", first, { isWhole: false }, "diff", first],
    ["opens on the whole file", null, first, { isWhole: false }, "whole", first],
    ["asked for the whole file", "-x", first, { isWhole: true }, "whole", null],
    ["asked and drawn", "-x", first, { isWhole: true, whole }, "whole", whole],
    ["drawn on", "-x", first, { isWhole: false, diff }, "diff", diff],
    ["no diff, one drawn before", null, first, { isWhole: false, diff }, "whole", first],
    ["closed", null, null, { isWhole: false }, "whole", null],
  ] as const)("%s", (_case, diffText, firstView, asked, view, drawn) => {
    expect(drawnFor({ hasDiff: diffText !== null, first: firstView }, asked)).toEqual({
      view,
      drawn,
    });
  });
});

describe("textFor", () => {
  it.each([
    ["diff", "-x"],
    ["whole", "abc"],
  ] as const)("the %s view", (view, text) => {
    expect(textFor({ diffText: "-x", row: { file: file("a") } }, view)).toBe(text);
  });
});

describe("words", () => {
  it.each([
    [0, 0, ""],
    [1, 1, "! 1 hidden character, a line break"],
    [3, 1, "! 3 hidden characters, 1 of them a line break"],
    [3, 2, "! 3 hidden characters, 2 of them line breaks"],
    [12000, 1000, "! 12,000 hidden characters, 1,000 of them line breaks"],
  ])("hiddenWords(%i, %i)", (hidden, breaks, words) => {
    expect(hiddenWords(hidden, breaks)).toBe(words);
  });

  it("names a blank source as what it is", () => {
    expect(cutName("", "(no source given)").shown).toBe("(no source given)");
  });
});

describe("sendApproval", () => {
  const view = (digest: string): ApproveView => ({
    review: review([file("SKILL.md")], digest),
    status: { kind: "idle" },
    changed: null,
    wasDigest: null,
    isUnread: false,
  });

  it("sends the digest on screen, and nothing for an incomplete review", () => {
    const send = vi.fn(() => Promise.resolve("ok"));
    expect(sendApproval(view(""), send)).toBeNull();
    void sendApproval(view("d1"), send);
    expect(send.mock.calls).toEqual([["n", "d1"]]);
  });

  it("sends nothing after a changed reply until the new review is marked read, each time", () => {
    const send = vi.fn(() => Promise.resolve("ok"));
    const newer = (from: ApproveView, digest: string) =>
      applyApproveResult(from, { kind: "changed", review: view(digest).review });
    const changed = newer(view("d1"), "d2");
    expect(sendApproval(changed, send)).toBeNull();
    const again = newer({ ...markRead(changed), isHeld: false }, "d3");
    expect(sendApproval(again, send)).toBeNull();
    expect(send).not.toHaveBeenCalled();
    void sendApproval({ ...markRead(again), isHeld: false }, send);
    expect(send.mock.calls).toEqual([["n", "d3"]]);
  });

  it("holds Approve for a second after the new review is marked read", () => {
    vi.useFakeTimers();
    const send = vi.fn(() => Promise.resolve("ok"));
    let now: ApproveView = { ...view("d2"), isUnread: true };
    readAndHold((change) => (now = change(now)));
    vi.advanceTimersByTime(READ_HOLD_MS - 1);
    expect(sendApproval(now, send)).toBeNull();
    vi.advanceTimersByTime(1);
    void sendApproval(now, send);
    expect(send.mock.calls).toEqual([["n", "d2"]]);
    vi.useRealTimers();
  });

  it("holds the review of a changed reply until a moment after it is released", () => {
    vi.useFakeTimers();
    let now = applyApproveResult(view("d1"), { kind: "changed", review: view("d2").review });
    vi.advanceTimersByTime(READ_HOLD_MS * 10);
    expect(now.isHeld).toBe(true);
    releaseLater((change) => (now = change(now)));
    vi.advanceTimersByTime(READ_HOLD_MS);
    expect(now.isHeld).toBe(false);
    vi.useRealTimers();
  });
});

describe("applyApproveResult", () => {
  const first = review([file("SKILL.md"), file("run.py")]);
  const view: ApproveView = {
    review: first,
    status: { kind: "waiting" },
    changed: null,
    wasDigest: null,
    isUnread: false,
  };

  it("re-opens the review on a changed reply, then reports a refusal in words", () => {
    const newer = review([file("SKILL.md", "other"), file("run.py"), file("new.md")], "d2");
    const changed = applyApproveResult(view, { kind: "changed", review: newer });
    expect(changed.review).toBe(newer);
    expect(changed.status.kind).toBe("idle");
    expect(changed.changed).toEqual(["SKILL.md", "new.md"]);
    expect(changed.wasDigest).toBe("d1");
    const denied = applyApproveResult(changed, {
      kind: "notInstalled",
      reason: "Not installed: no.",
    });
    expect(denied.status).toEqual({
      kind: "failed",
      line: "Not installed: no. It stays here as Not approved.",
    });
    const refused = applyApproveResult(changed, { kind: "refused", reason: "daemon down" });
    expect(refused.status).toEqual({ kind: "failed", line: "Not installed: daemon down" });
  });
});

describe("approveLabel", () => {
  const diff = { added: [], removed: [], changed: [] };
  it.each([
    [review([], "d", null), false, "Approve"],
    [review([], "d", null), true, "Approve as n"],
    [review([], "d", diff), false, "Approve and replace Yours: n"],
    // An installed copy that couldn't be compared is replaced all the same.
    [
      { ...review([], "d", null), diffError: "can't compare" },
      false,
      "Approve and replace Yours: n",
    ],
  ])("%#", (item, isRenamed, label) => {
    expect(approveLabel(item, isRenamed)).toBe(label);
  });
});

describe("approveOff", () => {
  const read = (keys: SkillKeys): Reading => ({ rows: [], notices: [], keys });
  it.each([
    ["still reading", null, "Checking for hidden characters…"],
    [
      "a read that failed",
      "failed" as const,
      "These files couldn't be checked, so this skill can't be approved here.",
    ],
    [
      "keys that can't be shown",
      read(skillKeys("---\n? a\n---\n")),
      "SKILL.md's keys can't all be shown (see above).",
    ],
    [
      "a repeated key, as its banner says",
      read(skillKeys("---\nhooks: 1\nhooks: 2\n---\n")),
      "SKILL.md sets the same key twice (see above).",
    ],
    ["keys that are shown", read({ kind: "shown", keys: [] }), undefined],
  ])("says why Approve is off: %s", (_case, reading, words) => {
    expect(approveOff(reading)).toBe(words);
  });
});
