// The words under the phone tabs: Chat's new count, Tasks' needs-you count
// (singular and plural), Voice's state, and nothing where there is nothing to say.
import { describe, expect, it } from "vitest";
import { tabWords } from "../../../src/mobile/words";
import type { TabCounts } from "../../../src/mobile/words";

describe("tabWords", () => {
  it.each<[string, TabCounts, Record<string, string>]>([
    [
      "nothing new, voice stopped",
      { chatNew: 0, needsYou: 0, voiceRunning: false, rooms: null },
      { home: "", chat: "", tasks: "", voice: "stopped", rooms: "" },
    ],
    [
      "counts, voice running",
      { chatNew: 2, needsYou: 2, voiceRunning: true, rooms: null },
      { home: "", chat: "2 new", tasks: "2 need you", voice: "running", rooms: "" },
    ],
    [
      "one each, before the first snapshot",
      { chatNew: 1, needsYou: 1, voiceRunning: null, rooms: null },
      { home: "", chat: "1 new", tasks: "1 needs you", voice: "", rooms: "" },
    ],
  ])("%s", (_case, counts, words) => {
    expect(tabWords(counts)).toEqual(words);
  });

  it.each([
    ["new beats to vote", { unread: 3, toVote: 1, isFailed: false }, "3 new"],
    ["to vote", { unread: 0, toVote: 2, isFailed: false }, "2 to vote"],
    ["nothing", { unread: 0, toVote: 0, isFailed: false }, ""],
    ["votes couldn't be checked", { unread: 0, toVote: null, isFailed: false }, "?"],
    ["unread couldn't be checked", { unread: null, toVote: 0, isFailed: false }, "?"],
    ["the last read failed", { unread: 3, toVote: 1, isFailed: true }, "?"],
  ])("rooms: %s", (_case, rooms, words) => {
    const counts = { chatNew: 0, needsYou: 0, voiceRunning: null, rooms };
    expect(tabWords(counts).rooms).toBe(words);
  });
});
