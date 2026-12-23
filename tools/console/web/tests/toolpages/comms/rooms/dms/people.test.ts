// The new-message picker: each person once, never yourself, and a search that can't hide a key.
import { describe, expect, it } from "vitest";
import type { Member } from "../../../../../src/api/rooms";
import { matches, reachable } from "../../../../../src/toolpages/comms/rooms/dms/people";

const member = (key: string, over: Partial<Member> = {}) =>
  ({ key, keyFull: "5B0D-E4A8", name: "Sam", you: false, online: false, ...over }) as Member;

describe("new direct message", () => {
  it("lists each person once by key, without you, and keeps two of one name apart", () => {
    const people = reachable([
      { name: "Website project", members: [member("me", { you: true }), member("a")] },
      { name: "Ops", members: [member("a", { online: true }), member("b")] },
    ]);
    expect(people.map((p) => [p.member.key, p.member.online, p.rooms])).toEqual([
      ["a", true, ["Website project", "Ops"]],
      ["b", false, ["Ops"]],
    ]);
  });

  it.each<[string, boolean]>([
    ["", true],
    ["sa", true],
    ["5b0d e4", true],
    ["5B0DE4A8", true],
    ["jo", false],
  ])("search %j", (query, isFound) => {
    expect(matches(member("a"), query)).toBe(isFound);
  });
});
