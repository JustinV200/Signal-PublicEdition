// The reply panel lists Main's replies after the page's own message, and nothing else.
import { describe, expect, it } from "vitest";
import type { LocalMessage } from "../../../src/state";
import { repliesAfter, streamsFrom } from "../../../src/toolpages/frame/chat/replyRows";

const msg = (
  id: string,
  role: "you" | "claude",
  partial: Partial<LocalMessage> = {},
): LocalMessage => ({ id, role, text: id, at: 0, kind: "chat", ...partial });

describe("repliesAfter", () => {
  it("returns Main's replies after the page's message only", () => {
    const messages = [
      msg("earlier", "claude"),
      msg("asked", "you"),
      msg("reply-1", "claude"),
      msg("manager-reply", "claude", { agent: "mgr-1" }),
      msg("note", "claude", { kind: "note" }),
      msg("reply-2", "claude", { agent: "main-1" }),
    ];
    const ids = repliesAfter(messages, "asked", "main-1").map((m) => m.id);
    expect(ids).toEqual(["reply-1", "reply-2"]);
    expect(repliesAfter(messages, "not-here-yet", "main-1")).toEqual([]);
  });
});

describe("streamsFrom", () => {
  it("starts at the send, then after the last finished reply", () => {
    expect(streamsFrom([], 1000)).toBe(1000);
    const reply = msg("reply", "claude", { at: "2026-12-15T14:00:00Z" });
    expect(streamsFrom([reply], 1000)).toBe(Date.parse("2026-12-15T14:00:00Z"));
  });
});
