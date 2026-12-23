// The Approve bar's layout in every state: the bar is only its two button rows, Approve alone on
// the first, and every word is in the box above them, so nothing said can move a button.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { ApproveBar } from "../../../src/skills/review/ApproveBar";
import type { ApproveView } from "../../../src/skills/review/reviewModel";

const BASE: ApproveView = {
  review: {
    name: "n",
    source: "s",
    digest: "d",
    fileCount: 0,
    totalBytes: 0,
    files: [],
    diff: null,
    diffError: "",
  },
  status: { kind: "idle" },
  changed: null,
  wasDigest: null,
  isUnread: false,
};
const CHANGED = { ...BASE, changed: ["SKILL.md"] };
const INCOMPLETE = { ...CHANGED, review: { ...BASE.review, digest: "" }, isUnread: true };

function bar(view: ApproveView, waitReason?: string): string {
  return renderToStaticMarkup(
    <ApproveBar
      view={view}
      label="Approve"
      waitReason={waitReason}
      warnings={1}
      notShown={1}
      binary={1}
      isShown={!waitReason}
      onApprove={vi.fn()}
      onRead={vi.fn()}
      onRemove={vi.fn()}
      onBack={vi.fn()}
    />,
  );
}

describe("ApproveBar", () => {
  it.each([
    ["ordinary", BASE, undefined, "none", "on"],
    ["checking", BASE, "Checking…", "none", "off"],
    ["waiting", { ...BASE, status: { kind: "waiting" as const } }, undefined, "none", "off"],
    ["unread", { ...CHANGED, isUnread: true }, undefined, "shown", "off"],
    ["unread and held", { ...CHANGED, isUnread: true, isHeld: true }, undefined, "shown", "off"],
    ["just read", { ...CHANGED, isHeld: true }, undefined, "none", "off"],
    ["read", CHANGED, undefined, "none", "on"],
    ["changed and incomplete", INCOMPLETE, undefined, "shown", "none"],
    [
      "installed",
      { ...BASE, status: { kind: "installed" as const, name: "n" } },
      undefined,
      "none",
      "gone",
    ],
  ])("keeps each button in its place: %s", (_case, view, wait, line, approve) => {
    const html = bar(view, wait);
    // The bar holds the words' box and then the two rows, and nothing else.
    const parts =
      /^<div class="[^"]*_bar_[^"]*"><div class="[^"]*_words_[^"]*">(.*)<\/div><div class="[^"]*_slot_[^"]*">(.*?)<\/div><div class="[^"]*_buttons_[^"]*">(.*?)<\/div><\/div>$/.exec(
        html,
      );
    expect(parts).not.toBeNull();
    const [, words, first, second] = parts ?? [];
    // Approve's row holds Approve alone, or nothing.
    const hasApprove = approve === "on" || approve === "off";
    expect(first.match(/<button/g)?.length ?? 0).toBe(hasApprove ? 1 : 0);
    if (hasApprove) expect(first.includes('disabled=""')).toBe(approve === "off");
    // No caption beside a button, where it could push one.
    expect(first).not.toContain("<span");
    expect(second.replace(/<[^>]*>/g, " ").trim()).toBe(approve === "gone" ? "" : "Remove  Back");
    expect(words.includes("I&#x27;ve read the new review")).toBe(line === "shown");
    // I've read, the words' only button here, waits out the hold too.
    if (line === "shown") expect(words.includes('disabled=""')).toBe(Boolean(view.isHeld));
  });
});
