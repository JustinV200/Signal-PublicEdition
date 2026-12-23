// The rooms words: unread and tab words, standings with and without when, and the
// cleaning of untrusted names and paths.
import { describe, expect, it } from "vitest";
import type { JoiningRow, RoomsListing, Standing } from "../../src/api/rooms";
import { joiningWords, roomsTabWords, unreadWords } from "../../src/rooms/words/listWords";
import { plainName } from "../../src/rooms/words/roomWords";
import { standingWords, writeBlock } from "../../src/rooms/words/standingWords";
import { visiblePath } from "../../src/ui";

const NOW = new Date(2026, 11, 21, 15, 0).getTime();
const AT = new Date(2026, 11, 21, 14, 2).toISOString();
const unread = (chat: number, mentions = 0) => ({ chat, agent: 0, mentions, events: 0 });

describe("list words", () => {
  it.each([
    [null, ""],
    [unread(0), ""],
    [unread(3), "3 new"],
    [unread(1, 1), "@ 1 mention"],
    [unread(4, 1), "@ 1 mention · 4 new"],
    [unread(2, 2), "@ 2 mentions"],
  ])("unread %j reads %j", (value, words) => {
    expect(unreadWords(value)).toBe(words);
  });

  it.each([
    [2, 5, "2 to vote"],
    [0, 5, "5 new"],
    [0, 0, ""],
    [null, 5, "? couldn't check votes"],
  ])("tab words for %i to vote and %i unread", (toVote, total, words) => {
    const listing = { toVote, unread: total, unchecked: [], rooms: [], dmRequests: [] };
    expect(roomsTabWords(listing as unknown as RoomsListing)).toBe(words);
  });

  it("puts files waiting for a check before unread messages", () => {
    const rooms = [{ sharesWaiting: 2 }, { sharesWaiting: null }, { sharesWaiting: 1 }];
    const listing = { toVote: 0, unread: 5, unchecked: [], rooms, dmRequests: [] };
    expect(roomsTabWords(listing as unknown as RoomsListing)).toBe("3 files to check");
    const asked = { ...listing, dmRequests: [{}] };
    expect(roomsTabWords(asked as unknown as RoomsListing)).toBe("1 wants to message you");
  });

  it("doesn't leave the tab blank when new messages couldn't be counted", () => {
    const listing = {
      toVote: 0,
      unread: 0,
      unchecked: ["unread"],
      rooms: [],
      dmRequests: [],
    } as unknown as RoomsListing;
    expect(roomsTabWords(listing)).toBe("? couldn't check for new messages");
  });

  it.each([
    ["requested", 2, "waiting for 2 votes"],
    ["requested", 1, "waiting for 1 vote"],
    ["syncing", null, "joining"],
    ["confirm_again", null, "check it before joining"],
    ["denied", null, "denied"],
    ["withdrawn", null, "cancelled, members can still vote"],
    ["joined", null, "joining"],
    ["left", null, "You left this room"],
    ["removed", null, "You were removed from this room"],
    ["ended", null, "This room has ended"],
    ["unknown", null, "? couldn't check where this stands"],
    [null, null, "? couldn't check where this stands"],
  ] as const)("joining at %s with %s votes left", (stage, votesLeft, words) => {
    expect(joiningWords({ stage, votesLeft } as JoiningRow)).toBe(words);
  });
});

describe("standing words", () => {
  it.each<[Standing, string | null, string]>([
    [{ state: "normal" }, null, ""],
    [{ state: "removed", at: null }, "Removed", "removed"],
    [{ state: "removed", at: AT }, "Removed · 14:02", "removed"],
    [{ state: "ended", at: null }, "This room has ended", "ended"],
    [{ state: "ended", at: AT }, "This room has ended · 14:02", "ended"],
    [{ state: "left" }, "You left this room", "left"],
    [{ state: "no_link", lastSynced: null }, "Read-only: no link to any member", "no link"],
    [{ state: "below_mode", yourMode: "secure" }, "You're still Secure here", ""],
    [
      { state: "unknown" },
      "? Couldn't check if you're still in this room",
      "? couldn't check membership",
    ],
  ])("%j", (standing, lead, flag) => {
    const words = standingWords(standing, NOW);
    expect(words?.lead ?? null).toBe(lead);
    expect(words?.flag ?? "").toBe(flag);
    const canWrite = standing.state === "normal" || standing.state === "below_mode";
    expect(writeBlock(standing) === null).toBe(canWrite);
  });
});

describe("untrusted text", () => {
  it.each([
    ["a\u202Eb\u2066c\u200Fd\u061C", "abcd"],
    ["  Sam\t\nReyes\u0007 ", "Sam Reyes"],
    ["\u202E \n", "(no name)"],
    ["x".repeat(200), `${"x".repeat(63)}…`],
    ["\u3164", "(no name)"],
    ["\u2800\u200B\u00AD\u2060\u{E0041}\u200D\uFE0F", "(no name)"],
    ["Sam\u200B\u200D", "Sam"],
    // The console's marks, their look-alikes, bullets and box drawing.
    ["■ Removed by Ali", "Removed by Ali"],
    ["◆ 1 to vote", "1 to vote"],
    ["● ○ ◐ ▶ ✓ ✕ ⚡", "(no name)"],
    ["⬤ ▪ ◼ ♦ ✔ ✖ ❌ ► • ‣ ∙ · ┃ ─ █ Sam", "Sam"],
    ["Sam · online ● 3 new", "Sam online 3 new"],
    ["! ? @ # : . , - – / + Sam", "Sam"],
    ["?■ @Ali", "Ali"],
    ["❶ ➓ ① ⓵ Sam ㆍ ꞏ", "Sam"],
    ["\u0301Sam", "Sam"],
    ['Sam 👩\u200D💻 ❤\uFE0F <b>="x"', "Sam bx"],
    // Honest names.
    ["José O’Brien-Smith, Jr. (Ops & QA) #2", "José O’Brien-Smith, Jr. (Ops & QA) #2"],
    ["Zoë “Zee” van_der C++ / R&D: ready?!", "Zoë “Zee” van_der C++ / R&D: ready?!"],
    ["Ніна Іваненко", "Ніна Іваненко"],
    ["山田 太郎", "山田 太郎"],
    ["أحمد علي", "أحمد علي"],
    ["प्रिया शर्मा", "प्रिया शर्मा"],
    ["Nguyễn Thị Ánh", "Nguyễn Thị Ánh"],
  ])("plainName(%j)", (name, shown) => {
    expect(plainName(name)).toBe(shown);
  });

  it("never lets a symbol but + out of a name", () => {
    // Seeded, so a failure replays.
    let seed = 20261221;
    const next = () => (seed = (seed * 48271) % 2147483647);
    const pick = () => {
      // Half from the blocks marks and emoji live in, half from anywhere.
      const [low, size] = next() % 2 ? [0x2000, 0x1000] : [0, 0x20000];
      return String.fromCodePoint(low + (next() % size));
    };
    for (let round = 0; round < 500; round += 1) {
      const name = Array.from({ length: 1 + (next() % 30) }, pick).join("");
      const left = plainName(name).replaceAll("+", "");
      expect(left, `name ${JSON.stringify(name)}`).not.toMatch(/\p{S}/u);
    }
  });

  it.each([
    ["a\u00A0b", "a<U+00A0>b"],
    ["a  b", "a<U+0020><U+0020>b"],
    ["a\u200Bb", "a<U+200B>b"],
    ["gpj\u202E.exe", "gpj<U+202E>.exe"],
    ["a\u2800b", "a<U+2800>b"],
    [" end ", "<U+0020>end<U+0020>"],
    ["shared/My notes/plan v2.md", "shared/My notes/plan v2.md"],
  ])("visiblePath(%j)", (path, shown) => {
    expect(visiblePath(path)).toBe(shown);
  });
});
