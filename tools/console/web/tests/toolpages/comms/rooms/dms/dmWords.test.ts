// What a direct message's state blocks, and what its questions promise.
import { describe, expect, it } from "vitest";
import type { DmRow } from "../../../../../src/api/rooms";
import {
  BLOCK_QUESTION,
  dmBlock,
  END_QUESTION,
  folderWords,
  shareQuestion,
} from "../../../../../src/toolpages/comms/rooms/dms/dmWords";

const dm = (over: Partial<DmRow>) =>
  ({ folder: false, you: false, them: false, filesFolder: null, ...over }) as DmRow;

describe("direct message words", () => {
  it.each([
    ["open", null],
    ["waiting", "Nobody can write until they accept"],
    ["ended", "This direct message has ended"],
    ["unknown", "Couldn't check this direct message"],
  ] as const)("a %s one blocks writing with %s", (state, words) => {
    expect(dmBlock({ state })).toBe(words);
  });

  it.each([
    [{}, "Chat only. Nothing but messages is shared."],
    [{ you: true }, "You said yes. It starts when Sam does too."],
    [{ them: true }, "Sam said yes. It starts when you do too."],
    [{ folder: true, you: true, them: true }, "Making the folder…"],
    [{ folder: true, filesFolder: "D:\\s" }, "Files in D:\\s sync to Sam."],
  ])("the folder %o reads %s", (over, words) => {
    expect(folderWords(dm(over), "Sam", "D:\\s")).toBe(words);
  });

  it("each question says who it reaches and what it does", () => {
    expect(END_QUESTION("K3F9 Sam")).toContain("with K3F9 Sam for both of you");
    expect(BLOCK_QUESTION("K3F9 Sam")).toContain("Block K3F9 Sam? This ends");
    expect(shareQuestion("K3F9 Sam", false, "")).toMatch(/to K3F9 Sam\. .* says yes too\.$/);
    const again = shareQuestion("K3F9 Sam", true, "D:\\s");
    expect(again).toMatch(/^Files in D:\\s .* starts at once\.$/);
  });
});
