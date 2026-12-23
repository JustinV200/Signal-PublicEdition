// The words of a save's answer, and the one request that writes: what it posts (the rules in the
// tool's snake_case with the base hash the page read) and how each refusal reads.
import { beforeEach, expect, it, vi } from "vitest";

const post = vi.fn();
vi.mock("../../../../src/api", async (importOriginal) => ({
  ...(await importOriginal<object>()),
  postToolAction: (...args: unknown[]) => post(...args),
}));

const { saveRules } = await import("../../../../src/toolpages/desk/browser/rules/model/rulesApi");

const RULES = {
  allow: ["github.com"],
  deny: [],
  isAllowAll: true,
  alwaysConfirm: ["purchase"],
  patterns: [],
  confirmTimeoutS: 120,
  noConfirmOrigins: [],
};

beforeEach(() => post.mockReset());

it("posts the rules and the base hash", async () => {
  post.mockResolvedValue({ ok: true, asked: true, changed: true });
  await saveRules("desktop", RULES, "abc");
  expect(post).toHaveBeenCalledWith("/api/tools/browser/rules", {
    profile: "desktop",
    rules: {
      allow: ["github.com"],
      deny: [],
      allow_all: true,
      always_confirm: ["purchase"],
      patterns: [],
      confirm_timeout_s: 120,
      no_confirm_origins: [],
    },
    base_hash: "abc",
  });
});

it.each([
  [
    "allowed",
    { ok: true, asked: true, changed: true },
    true,
    "✓ Allowed on the desktop and saved.",
  ],
  [
    "stricter",
    { ok: true, asked: false, changed: true },
    true,
    "✓ Saved. Every change was stricter, so no dialog was needed.",
  ],
  ["nothing", { ok: true, asked: false, changed: false }, true, "Nothing to save."],
  ["denied", { ok: false, reason: "denied" }, false, "✗ Denied on the desktop: nothing changed."],
  [
    "no answer",
    { ok: false, reason: "denied", timed_out: true },
    false,
    "✗ No answer in 120 s: nothing changed.",
  ],
  [
    "stale",
    { ok: false, reason: "stale", words: "Changed somewhere else." },
    false,
    "✗ Changed somewhere else.",
  ],
  [
    "invalid",
    { ok: false, reason: "invalid", words: "x", errors: { allow: "bad host" } },
    false,
    "✗ Not saved: fix the marked fields",
  ],
  [
    "too long",
    { ok: false, reason: "too_long", words: "Too many changes." },
    false,
    "✗ Too many changes.",
  ],
])("%s", async (_, reply, isSaved, words) => {
  post.mockResolvedValue(reply);
  const { outcome } = await saveRules("desktop", RULES, "abc");
  expect(outcome.isSaved).toBe(isSaved);
  expect(outcome.words).toBe(words);
});

it("keeps the tool's field errors and reads a failed request as words", async () => {
  post.mockResolvedValueOnce({ ok: false, reason: "invalid", errors: { allow: "bad host", n: 3 } });
  expect((await saveRules("desktop", RULES, "abc")).outcome.fieldErrors).toEqual({
    allow: "bad host",
  });
  post.mockRejectedValueOnce(new Error("the desktop dialog is already up; answer it first"));
  expect((await saveRules("desktop", RULES, "abc")).outcome.words).toBe(
    "✗ the desktop dialog is already up; answer it first",
  );
});
