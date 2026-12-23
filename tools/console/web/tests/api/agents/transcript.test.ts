// The transcript parser: a daemon page becomes safe, typed entries (unknown kinds dropped, bad
// numbers 0, control and direction-override characters stripped, `found: false` kept).
import { describe, expect, it } from "vitest";
import { parseTranscript } from "../../../src/api";

describe("parseTranscript", () => {
  it("keeps known entries, drops unknown kinds and cleans text", () => {
    const page = parseTranscript({
      found: true,
      kind: "implementer",
      description: "Read the page",
      finished: false,
      size: "big",
      start: 5,
      end: 40,
      has_earlier: true,
      prompt: { kind: "prompt", text: "Do it", at: "2026-12-20T10:00:00Z", offset: 0 },
      entries: [
        { kind: "text", text: "a\u001b[31mb\u202ec", at: "t", offset: 9 },
        { kind: "tool_call", name: "Read", tool_use_id: "u1", input: "{}", at: "t", offset: "x" },
        { kind: "tool_result", tool_use_id: "u1", text: "ok", is_error: true, at: "t", offset: 30 },
        { kind: "thinking", text: "hidden", offset: 31 },
        "junk",
      ],
    });
    expect(page.size).toBe(0);
    expect(page.hasEarlier).toBe(true);
    expect(page.prompt?.kind).toBe("prompt");
    expect(page.entries.map((entry) => entry.kind)).toEqual(["text", "tool_call", "tool_result"]);
    expect(page.entries[0]).toMatchObject({ text: "a[31mbc" });
    expect(page.entries[1]).toMatchObject({ toolUseId: "u1", offset: 0 });
    expect(page.entries[2]).toMatchObject({ isError: true });
  });

  it("reads found:false and rejects a reply that isn't an object", () => {
    expect(parseTranscript({ found: false }).found).toBe(false);
    expect(() => parseTranscript(null)).toThrow();
  });
});
