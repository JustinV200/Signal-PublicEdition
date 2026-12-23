// What's typed on the way into a room, and a late reply not moving the owner.
import { describe, expect, it } from "vitest";
import { isPlainEnter } from "../../../../../src/toolpages/comms/rooms/create";
import {
  changeCreateDraft,
  clearSentDraft,
  createDraftNow,
} from "../../../../../src/toolpages/comms/rooms/create/draft";
import { folderName } from "../../../../../src/toolpages/comms/rooms/create/folderName";
import {
  caretAfter,
  codeDraft,
} from "../../../../../src/toolpages/comms/rooms/join/code/codeDraft";
import {
  closePlace,
  isStillHere,
  openPlace,
  placeMark,
} from "../../../../../src/toolpages/comms/rooms/nav";

describe("typing", () => {
  it.each([
    [" r4t9p-k7q4mz ", "R4T9P-K7Q4MZ"],
    ["oil", "011"],
    ["R4T9P", "R4T9P"],
    ["R4T9PK", "R4T9P-K"],
    ["R4T9PK7Q4MZEXTRA", "R4T9P-K7Q4MZ"],
  ])("a code typed as %s", (typed, draft) => {
    expect(codeDraft(typed)).toBe(draft);
  });

  it("a made room clears only the draft it was made from", () => {
    changeCreateDraft({ name: "First" });
    const sent = createDraftNow()!;
    changeCreateDraft({ name: "Second" });
    clearSentDraft(sent);
    expect(createDraftNow()?.name).toBe("Second");
    clearSentDraft(createDraftNow()!);
    expect(createDraftNow()).toBeNull();
  });

  it("keeps the caret after the same characters", () => {
    expect(caretAfter("R4T9PK", 6)).toBe(7);
    expect(caretAfter("R4XT9P-K", 3)).toBe(3);
  });

  // The cases of the rooms tool's own test_room_folders.py.
  it.each([
    ["Team A", "Team A"],
    ["a/b\\c", "a_b_c"],
    ["bad:name?", "bad_name_"],
    ["  dots... ", "dots"],
    ["...", "Room"],
    ["con.txt", "con_.txt"],
    ["COM¹", "COM¹_"],
    ["conout$.txt", "conout$_.txt"],
    ["a\ud800b", "ab"],
    ["x\u200by", "xy"],
    ["n".repeat(80), "n".repeat(64)],
  ])("the folder of %j", (name, folder) => {
    expect(folderName(name)).toBe(folder);
  });

  it.each([
    [false, false, true],
    [true, false, false],
    [false, true, false],
  ])("Enter repeated %s, composing %s", (repeat, isComposing, isPlain) => {
    const event = { key: "Enter", repeat, nativeEvent: { isComposing } };
    expect(isPlainEnter(event)).toBe(isPlain);
  });
});

describe("a late reply", () => {
  it.each<[string, () => void, boolean, boolean]>([
    ["same place", () => openPlace({ kind: "join" }), true, true],
    [
      "left and opened again",
      () => {
        closePlace();
        openPlace({ kind: "join" });
      },
      true,
      false,
    ],
    ["place gone", () => closePlace(), true, false],
    ["asker unmounted", () => {}, false, false],
  ])("%s", (_, move, isMounted, moves) => {
    openPlace({ kind: "join" });
    const noted = placeMark();
    move();
    expect(isStillHere(isMounted, noted, placeMark())).toBe(moves);
  });
});
