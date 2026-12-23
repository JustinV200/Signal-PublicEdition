// The skills api reads a 409's body (a name clash, a fresh review) that `request()` throws
// away, and approves exactly what was opened.
import { afterEach, describe, expect, it, vi } from "vitest";
import { approveSkill, importSkill, parseReview } from "../../../src/api/skills";

const REVIEW = {
  name: "meeting-notes",
  source: "folder C:\\x",
  digest: "newdigest",
  fileCount: 1,
  totalBytes: 5,
  files: [{ path: "SKILL.md", size: 5, sha256: "ab", binary: false, text: "hello" }],
  diff: null,
};

/** Stubs fetch with one reply and returns the spy, to read the posted body. */
function stubReply(status: number, body: unknown) {
  const spy = vi.fn(async () => new Response(JSON.stringify(body), { status }));
  vi.stubGlobal("fetch", spy);
  return spy;
}

function postedBody(spy: ReturnType<typeof vi.fn>): string {
  return (spy.mock.calls[0] as unknown as [string, RequestInit])[1].body as string;
}

afterEach(() => vi.unstubAllGlobals());

describe("approveSkill", () => {
  it.each([
    ["installed", 200, { installed: true, name: "meeting-notes" }],
    ["notInstalled", 200, { installed: false, reason: "Not installed: denied." }],
    ["changed", 409, { error: "changed", review: REVIEW }],
    ["refused", 409, { error: "daemon down" }],
  ])("posts the opened digest and reads the %s reply", async (kind, status, body) => {
    const spy = stubReply(status, body);
    const result = await approveSkill("meeting-notes", "abc123");
    expect(postedBody(spy)).toBe('{"name":"meeting-notes","digest":"abc123"}');
    expect(result.kind).toBe(kind);
    if (result.kind === "changed") expect(result.review.digest).toBe("newdigest");
  });
});

describe("importSkill", () => {
  it.each([
    [409, { error: "taken", clash: { name: "ponytail", canReplace: false } }, "clash"],
    [409, { error: "no SKILL.md" }, "refused"],
    [200, { name: "meeting-notes", fileCount: 2 }, "imported"],
  ])("tells a %s reply apart (%#)", async (status, body, kind) => {
    stubReply(status, body);
    const result = await importSkill({ kind: "folder", source: "C:\\x" });
    expect(result.kind).toBe(kind);
  });

  it("sends name and replace only when given", async () => {
    const spy = stubReply(200, { name: "x" });
    await importSkill({ kind: "git", source: "https://a/b", name: "b-2" });
    expect(JSON.parse(postedBody(spy))).toEqual({
      kind: "git",
      source: "https://a/b",
      name: "b-2",
    });
  });
});

describe("parseReview", () => {
  const whole = { path: "SKILL.md", size: 3, sha256: "ab", binary: false, text: "abc" };
  const complete = { name: "n", digest: "d", fileCount: 1, files: [whole], diff: null };
  const lists = { added: [], removed: [], changed: [] };

  it.each([
    ["a blank path", { files: [{ ...whole, path: "" }] }],
    ["a row that isn't an object", { files: ["nonsense"] }],
    ["missing text", { files: [{ ...whole, text: undefined }] }],
    ["a wrong count", { fileCount: 2 }],
    ["no digest", { digest: "" }],
    ["binary that isn't a boolean", { files: [{ ...whole, binary: "no" }] }],
    ["no size", { files: [{ ...whole, size: undefined }] }],
    ["no hash", { files: [{ ...whole, sha256: "" }] }],
    ["a changed entry without a path", { diff: { ...lists, changed: [{ diff: "-a" }] } }],
    ["an added entry that isn't a path", { diff: { ...lists, added: [7] } }],
    ["removed that isn't a list", { diff: { ...lists, removed: "a" } }],
    ["no diff key", { diff: undefined }],
    ["a diff that isn't an object", { diff: "none" }],
    ["a diff with no lists", { diff: {} }],
    ["a missing list", { diff: { added: [], changed: [] } }],
    ["a blank error", { diff: { error: "  " } }],
    ["an error that isn't words", { diff: { ...lists, error: 5 } }],
    ["an added path that isn't a file", { diff: { ...lists, added: ["gone.sh"] } }],
    ["a changed path that isn't a file", { diff: { ...lists, changed: [{ path: "gone.sh" }] } }],
  ])("keeps every row of an incomplete reply, with no digest: %s", (_case, change) => {
    expect(parseReview(complete)?.digest).toBe("d");
    const raw = { ...complete, ...change };
    const review = parseReview(raw);
    expect(review?.files).toHaveLength(raw.files.length);
    expect(review).not.toHaveProperty("isWhole");
    // A row the page can't use says so in words.
    if (JSON.stringify(change).includes("files")) {
      expect(review?.files[0].note).toBe("this file can't be shown");
    }
    expect(review?.digest).toBe("");
  });

  it.each([
    ["no installed copy", null],
    ["nothing changed", lists],
    [
      "added, changed and removed files",
      { added: ["SKILL.md"], removed: ["old.txt"], changed: [{ path: "SKILL.md", diff: "" }] },
    ],
    ["words for why it couldn't compare", { error: "The installed copy can't be compared: x" }],
  ])("takes every diff the server sends: %s", (_case, diff) => {
    expect(parseReview({ ...complete, diff })?.digest).toBe("d");
  });

  it("reads binary files without text, and the diff or its error", () => {
    const raw = {
      ...REVIEW,
      files: [
        ...REVIEW.files,
        { path: "data/m.bin", size: 9, sha256: "cd", binary: true, text: null },
      ],
    };
    const review = parseReview(raw);
    expect(review?.files.map((file) => file.path)).toEqual(["SKILL.md", "data/m.bin"]);
    expect(review?.files[1].text).toBeNull();
    const withError = parseReview({ ...raw, diff: { error: "x" } });
    expect(withError?.diff).toBeNull();
    expect(withError?.diffError).toBe("x");
    const row = { path: "SKILL.md", diff: "", note: "too long" };
    expect(parseReview({ ...raw, diff: { changed: [row] } })?.diff?.changed).toEqual([row]);
  });
});
