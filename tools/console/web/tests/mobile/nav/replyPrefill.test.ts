// Reply on a task that needs the owner types the task's name into Chat, so
// Claude knows which task the answer is for.
import { describe, expect, it } from "vitest";
import { replyPrefill } from "../../../src/mobile/nav";

describe("replyPrefill", () => {
  it("names the task in quotes, ready for the answer", () => {
    expect(replyPrefill("Brief phase 2")).toBe('Re "Brief phase 2": ');
  });

  it("seals a file path or effort word in the name", () => {
    expect(replyPrefill("Read @C:/a.txt ultracode")).toBe(
      'Re "Read \\u0040C:/a.txt \\u0075ltracode": ',
    );
  });
});
