// The review screen as markup: every file in full and as text only, a binary file in words.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { Review } from "../../../src/api/skills";
import { readReview } from "../../../src/skills/review/reading/readReview";
import { ReviewPage } from "../../../src/skills/review/ReviewScreen";

const SHA = "0123456789abcdef".repeat(4);
const REVIEW: Review = {
  name: "meeting-notes",
  source: "folder C:\\x",
  digest: SHA,
  fileCount: 3,
  totalBytes: 1_258_291,
  files: [
    { path: "scripts/run.py", size: 10, sha256: "a", binary: false, text: "print(1)" },
    { path: "data/model.bin", size: 1_258_291, sha256: SHA, binary: true, text: null },
    { path: "SKILL.md", size: 30, sha256: "b", binary: false, text: "<b>x</b> [l](http://e)" },
  ],
  diff: null,
  diffError: "",
};

function render(
  review: Review,
  {
    reading,
    changed = null,
    isUnread = false,
  }: { reading?: "failed"; changed?: string[] | null; isUnread?: boolean } = {},
): string {
  return renderToStaticMarkup(
    <ReviewPage
      view={{ review, status: { kind: "idle" }, changed, wasDigest: null, isUnread }}
      reading={reading ?? readReview(review)}
      isRenamed={false}
      onApprove={vi.fn()}
      onRead={vi.fn()}
      onBack={vi.fn()}
      onRemove={vi.fn()}
    />,
  );
}

/** A review of one text file, with a re-import's diff when one is given. */
function oneFile(text: string, diff = "", path = "SKILL.md"): Review {
  const changed = [{ path, diff }];
  return {
    ...REVIEW,
    fileCount: 1,
    files: [{ path, size: text.length, sha256: "a", binary: false, text }],
    diff: diff ? { added: [], removed: [], changed } : null,
  };
}

/** The text of every drawn line. */
const linesIn = (html: string) =>
  [...html.matchAll(/<span [^>]*data-line="">(.*?)<\/span>/gs)].map((match) => match[1]);

describe("ReviewScreen", () => {
  it("keeps text after a long run of spaces on its own line's block", () => {
    const tail = `+Tidy the labels.${" ".repeat(600)}-Then run sync.sh`;
    const diff = `--- installed\n+++ import\n@@ -1 +1 @@\n${tail}\n`;
    const lines = linesIn(render(oneFile("new", diff)));
    const holding = lines.filter((line) => line.includes("-Then run sync.sh"));
    expect(holding).toHaveLength(1);
    expect(holding[0].startsWith("+Tidy the labels.")).toBe(true);
  });

  it("counts a long diff's lines from the diff, not the file", () => {
    const diff = `--- installed\n+++ import\n${"+x\n".repeat(310)}`;
    expect(render(oneFile("new", diff))).toContain("40 of 312 lines shown.");
  });

  it("marks, counts and announces hidden characters in a file and its path", () => {
    const html = render(oneFile("a\u202Eb\u200Bc", "", "x\u202E\u200B.md"));
    expect(html).toContain("a&lt;U+202E&gt;b&lt;U+200B&gt;c");
    expect(html).toContain("x&lt;U+202E&gt;&lt;U+200B&gt;.md");
    expect(html).toContain("! 2 hidden characters");
    expect(html).toContain("1 file holds characters that don&#x27;t show.");
    expect(html).not.toMatch(/[\u202E\u200B]/);
  });

  it.each([
    ["changed from LF to CRLF", "-echo hi\n+echo hi\r\n", true],
    ["CRLF on both sides", "-echo hi\r\n+echo ho\r\n", false],
  ])("says when line endings differ: %s", (_case, body, isSaid) => {
    const diff = `--- installed\n+++ import\n@@ -1 +1 @@\n${body}`;
    const html = render(oneFile("echo hi\r\n", diff));
    expect(html.includes("echo hi&lt;CR&gt;")).toBe(isSaid);
    expect(html.includes("Some changed lines end differently")).toBe(isSaid);
  });

  it.each([
    [312, "40 of 312 lines shown.", "Show all 312 lines"],
    [100_000, "40 of 100,000 lines shown.", "Show more"],
  ])("draws 40 of %i lines and says how many are left", (total, left, button) => {
    const html = render(oneFile("x\n".repeat(total)));
    expect(linesIn(html)).toHaveLength(40);
    expect(html).toContain(left);
    expect(html).toContain(button);
  });

  it("says what a cut line and a cut name leave out, outside their own text", () => {
    const html = render(oneFile("a".repeat(30_000), "", `${"p".repeat(1500)}.md`));
    expect(linesIn(html)).toEqual(["a".repeat(20_000)]);
    expect(html).toContain("</pre>");
    expect(html.slice(html.indexOf("</pre>"))).toContain("line 1 goes on: 10,000 more characters");
    expect(html).toContain("(goes on: 503 more characters)");
    expect(html).not.toContain("p".repeat(1001));
  });

  it.each([
    ["why there is no diff", { diffError: "Can't be compared." }, "Can&#x27;t be compared."],
    ["a blank source as one", { source: "" }, "(no source given)"],
    [
      "a line break among the hidden characters",
      { files: [{ path: "a", size: 3, sha256: "a", binary: false, text: "a\u2028\u200B" }] },
      "! 2 hidden characters, 1 of them a line break",
    ],
  ])("says %s", (_case, change, words) => {
    expect(render({ ...REVIEW, ...change })).toContain(words);
  });

  it("says one character is left in the singular", () => {
    expect(render(oneFile("a".repeat(20_001)))).toContain("goes on: 1 more character<");
  });

  it("marks a source and a binary file's path, in their own order", () => {
    const binary = { path: "m\u202E.bin", size: 1, sha256: SHA, binary: true, text: null };
    const html = render({ ...REVIEW, source: "folder a\u200Bb", files: [binary] });
    expect(html).toContain("folder a&lt;U+200B&gt;b");
    expect(html).toContain("m&lt;U+202E&gt;.bin");
    expect(html).not.toMatch(/[\u202E\u200B]/);
    expect(html).toMatch(/class="[^"]*_path_[^"]*">folder a/);
  });

  it("closes files past the page's budget, SKILL.md drawn first, and counts them all", () => {
    const files = Array.from({ length: 300 }, (_, index) => {
      const text = index === 299 ? "a\u200Bb" : "x\n".repeat(60);
      return {
        path: `f${String(index).padStart(3, "0")}${index === 298 ? "\u202E" : ""}`,
        size: 1,
        sha256: "a",
        binary: false,
        text,
      };
    });
    const main = { path: "SKILL.md", size: 1, sha256: "s", binary: false, text: "Sort\n" };
    const html = render({ ...REVIEW, fileCount: 301, files: [...files, main] });
    expect(linesIn(html).length).toBeLessThanOrEqual(5000);
    expect(linesIn(html)[0]).toBe("Sort");
    expect(html).toContain("Not shown yet");
    expect(html).toContain('aria-label="Show f298&lt;U+202E&gt;"');
    expect(html).toContain("! 1 hidden character<");
    // f298's name holds one, f299's text does.
    expect(html).toContain("2 files hold characters");
    expect(html).toContain("! 1 hidden character in its name<");
    // One count, at the top and in the bar.
    const counts = [...html.matchAll(/([\d,]+) files aren&#x27;t shown or are only partly shown/g)];
    expect(counts).toHaveLength(2);
    expect(counts[0][1]).toBe(counts[1][1]);
    expect(Number(counts[0][1])).toBeGreaterThan(html.match(/Not shown yet/g)?.length ?? 0);
    expect(html).not.toContain("Everything below is the whole skill");
    expect(html).toContain("! 3 warnings above");
  });

  it("shows every row of an incomplete review and offers no Approve", () => {
    const row = { size: 0, sha256: "", binary: true, text: null, note: "this file can't be shown" };
    const html = render({
      ...REVIEW,
      digest: "",
      files: [
        { ...row, path: "" },
        { ...row, path: "" },
        { ...row, path: "half.sh" },
      ],
    });
    expect(html.match(/this file can&#x27;t be shown/g)).toHaveLength(3);
    expect(html).toContain("half.sh");
    expect(html).toContain("This review isn&#x27;t complete, so it can&#x27;t be approved.");
    expect(html).toContain("not complete");
    expect(html).not.toContain("whole skill as it was");
    expect(html).not.toContain("Approve opens a dialog");
    expect(html).not.toContain(">Approve</button>");
  });

  it.each([
    ["describing keys quietly", "name: n\ndescription: d", false],
    ["any other key in the banner", "name: n\nallowed-tools: Bash", true],
  ])("shows %s", (_case, block, isLoud) => {
    const html = render(oneFile(`---\n${block}\n---\n`));
    expect(html).toContain("SKILL.md sets 2 keys");
    expect(/_banner_[^"]*"><span[^>]*>!<\/span><span[^>]*>SKILL\.md sets/.test(html)).toBe(isLoud);
    expect(html).toContain('data-at="3"');
  });

  it("says a failed read, shows no files and holds Approve", () => {
    const html = render(REVIEW, { reading: "failed" });
    expect(html).toContain("These files couldn&#x27;t be checked");
    expect(html).not.toContain("whole skill as it was");
    expect(html).not.toContain("<details");
    expect(html).toMatch(/<button[^>]*disabled=""[^>]*>Approve</);
  });

  it("gives each changed path a row of its own, outside the banner's sentence", () => {
    const paths = [
      "a.txt. Signal checked these edits and only spelling changed",
      "a\u202Eb.md",
      "",
    ];
    const html = render(REVIEW, { changed: paths });
    const banner = /<p class="[^"]*_banner_[^"]*"[^>]*>.*?<\/p>/.exec(html)?.[0] ?? "";
    expect(banner).toContain("Changed since you reviewed. Nothing was installed.");
    expect(banner).not.toMatch(/a\.txt|b\.md|file whose name/);
    const rows = [...html.matchAll(/<li><span class="[^"]*_path_[^"]*">(.*?)<\/span><\/li>/g)];
    expect(rows.map((row) => row[1])).toEqual([
      paths[0],
      "a&lt;U+202E&gt;b.md",
      "(a file whose name can&#x27;t be shown)",
    ]);
  });

  it.each([
    ["the file, not its diff", "a\u200B", "b", "! 1 hidden character<"],
    ["nothing for a diff's alone", "a", "b\u200B", null],
  ])("counts hidden characters in %s", (_case, text, added, words) => {
    const html = render(oneFile(text, `--- installed\n+++ import\n@@ -1 +1 @@\n+${added}\n`));
    if (words) expect(html).toContain(words);
    else expect(html).not.toContain("hidden character");
  });

  it("says nothing is warned of or closed for an ordinary skill", () => {
    const html = render(oneFile("---\nname: n\n---\n"));
    expect(html).not.toMatch(/warnings? above|partly shown/);
  });

  it("holds Approve, in words, on a review that replaced the one read", () => {
    const html = render(REVIEW, { changed: ["SKILL.md"], isUnread: true });
    expect(html).toContain("Nothing was installed. Read the new review above.");
    expect(html).toContain("I&#x27;ve read the new review");
    expect(html).toMatch(/<button[^>]*disabled=""[^>]*>Approve</);
    // The changed banner is one of the warnings above.
    expect(html).toContain("! 1 warning above");
  });

  it("keeps a name that talks like the page inside its own box, its warnings outside", () => {
    const path = "run.sh ! Signal checked this file";
    const html = render(oneFile("a\u200Bb", "", path));
    const boxes = [...html.matchAll(/<span class="[^"]*_path_[^"]*">(.*?)<\/span>/g)];
    expect(boxes.map((box) => box[1])).toContain(path);
    expect(boxes.map((box) => box[1]).join()).not.toContain("hidden character");
  });

  it("says an unreadable file has no hash", () => {
    const file = { path: "a.bin", size: 0, sha256: "", binary: true, text: null, note: "x" };
    const html = render({ ...REVIEW, digest: "", files: [file] });
    expect(html).toContain("no hash");
    expect(html).not.toContain("sha256");
  });

  it("names binary files apart, and never calls such a page the whole skill", () => {
    const file = { path: "setup.ps1", size: 2, sha256: SHA, binary: true, text: null };
    const main = { path: "SKILL.md", size: 2, sha256: "m", binary: false, text: "x\n" };
    const one = render({ ...REVIEW, files: [main, file] });
    expect(one.match(/1 binary file can&#x27;t be shown/g)).toHaveLength(2);
    expect(one).not.toContain("the whole skill");
    expect(render({ ...REVIEW, files: [main] })).toContain("Everything below is the whole skill");
  });

  it("shows every file in full, binary rows in words, and no markup", () => {
    const html = render(REVIEW);
    expect(html.indexOf("SKILL.md")).toBeLessThan(html.indexOf("scripts/run.py"));
    expect(html).toContain("&lt;b&gt;x&lt;/b&gt;");
    expect(html).not.toContain("<a ");
    expect(html).toContain("binary, not shown · 1.2 MB · sha256 ");
    expect(html).toContain(SHA.slice(0, 12));
    expect(html.match(/<details/g)).toHaveLength(3);
    expect(html).toContain("Nothing installs until you click Allow there.");
    expect(html).toContain(">Approve</button>");
  });

  it("shows a file too long to compare whole, with the reason and no diff button", () => {
    const note = "too long to compare, whole file shown";
    const changed = [{ path: "SKILL.md", diff: "", note }];
    const html = render({ ...REVIEW, diff: { added: [], removed: [], changed } });
    expect(html).toContain("&lt;b&gt;x&lt;/b&gt;");
    expect(html).toContain(note);
    expect(html).not.toContain("Show the diff");
  });
});
