// The room's skill list: members' words can't pass for a state, an unread list claims none,
// and taking back is offered whatever was read.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { RoomHead, RoomSkill, RoomSkillsPart } from "../../../../../src/api/rooms";
import type { PartView } from "../../../../../src/rooms";
import type { SectionProps } from "../../../../../src/toolpages/comms/rooms/settings/parts";
import { SkillsSection } from "../../../../../src/toolpages/comms/rooms/settings/skills";
import { isStillApproved } from "../../../../../src/toolpages/comms/rooms/settings/skills/skillWords";

vi.mock("../../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  useRoomAction: () => ({ isPending: false, outcome: null, lineRef: { current: null } }),
}));

const skill = (over: Partial<RoomSkill>): RoomSkill => ({
  name: "lab",
  digest: "d",
  description: "",
  fileCount: 2,
  totalBytes: 3100,
  state: "not_approved",
  problem: null,
  ...over,
});
const failed = { error: "no", fix: "", command: "", code: "" } as const;

function draw(rows: RoomSkill[], isFailed = false, isIdle = false): string {
  const skills: PartView<RoomSkillsPart> = {
    data: { available: true, reason: null, autoApprove: false, skills: rows, unchecked: [] },
    error: isFailed ? failed : null,
  };
  const props = {
    room: { id: "r" } as RoomHead,
    settings: { data: null, error: failed },
    skills,
    isIdle,
    blockedWhy: null,
  } as unknown as SectionProps;
  return renderToStaticMarkup(<SkillsSection {...props} />);
}

const count = (html: string, words: string) => html.split(words).length - 1;

describe("SkillsSection", () => {
  it.each([
    ["a name that reads as a state", skill({ name: "✓ Approved" }), "Skill: <span"],
    ["a description that does", skill({ description: "✓ Approved" }), "Description: <span"],
    ["markup in a name", skill({ name: "<img src=x>" }), "&lt;img"],
    ["a right-to-left override", skill({ name: "a\u202Eb" }), "U+202E"],
  ])("keeps %s in its place", (_name, row, expected) => {
    const html = draw([row]);
    expect(html).toContain("Not approved");
    expect(html).toContain(expected);
    expect(html).not.toContain("<img src");
    expect(html).not.toContain("\u202E");
  });

  it("never shows a refused skill as approved, and offers no Review of it", () => {
    const html = draw([skill({ state: "approved", problem: "too big" })]);
    expect(html).toContain("Not usable");
    expect(html).not.toMatch(/> Approved/);
    expect(html).not.toContain(">Review</button>");
    expect(count(html, "Take approval back")).toBe(1);
  });

  it("claims no state after a failed read, and still takes back", () => {
    const html = draw([skill({ state: "approved" })], true);
    expect(html).toContain("Couldn&#x27;t load this room&#x27;s skills");
    expect(html).not.toMatch(/> Approved/);
    expect(html).not.toContain(">Review</button>");
    expect(html).toContain("Take approval back");
    expect(html).toContain("Turn automatic approval off");
  });

  // What the `Approved: <name>` line asks before it shows.
  it.each<[string, Partial<RoomSkill>, boolean]>([
    ["approved", { state: "approved" }, true],
    ["taken back", { state: "not_approved" }, false],
    ["taken back under automatic approval", { state: "auto_approved" }, false],
    ["changed since", { state: "changed" }, false],
  ])("calls a skill %s still approved: %#", (_name, over, expected) => {
    expect(isStillApproved([skill(over)], "lab")).toBe(expected);
  });

  it("draws only take-backs where the mode doesn't use skills", () => {
    const rows = [skill({ name: "old", state: "changed" }), skill({ name: "new" })];
    const html = draw(rows, false, true);
    expect(count(html, "Take approval back")).toBe(1);
    expect(html).not.toContain(">new<");
    expect(html).not.toContain(">Review</button>");
    expect(html).not.toContain("automatically</button>");
  });
});
