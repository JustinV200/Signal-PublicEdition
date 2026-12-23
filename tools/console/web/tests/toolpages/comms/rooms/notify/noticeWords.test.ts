// The notification's words: one per kind, and no member can write the console's part.
import { describe, expect, it } from "vitest";
import type { RoomNotice } from "../../../../../src/api/rooms";
import { noticeWords } from "../../../../../src/toolpages/comms/rooms/notify/noticeWords";

const base: RoomNotice = {
  id: "1",
  room: "r",
  roomName: "Website project",
  kind: "message",
  who: "Sam",
  whoKey: "7F3A 91C2",
  thread: "chat",
  at: "",
  text: "hi",
  paths: [],
  morePaths: false,
  withMain: null,
  isMe: false,
};
const SAM = "7F3A 91C2 \u2068Sam\u2069";
const words = (change: Partial<RoomNotice>) => noticeWords({ ...base, ...change });

describe("notification words", () => {
  it.each<[Partial<RoomNotice>, string, string[]]>([
    [{}, "New message in a room", [`From: ${SAM}`, "They wrote: hi"]],
    [{ thread: "agent" }, "New in a room's agent thread", [`Posted by: ${SAM}`, "The text: hi"]],
    [{ kind: "mention", text: "" }, "You were mentioned in a room", [`From: ${SAM}`]],
    [
      { kind: "join_request" },
      "Someone asks to join a room",
      ["Open the room to look at the request.", `Asked by: ${SAM}`],
    ],
    [
      { kind: "share_waiting" },
      "A file is waiting for your check",
      ["Your agent wants to share it. Open the room to look."],
    ],
    [{ kind: "kick", isMe: true }, "You were removed from a room", []],
    [
      { kind: "overlap", paths: ["a", "b", "c"] },
      "Overlap in a room's code",
      [`With: ${SAM}`, "Files: a, b and more"],
    ],
    [
      { kind: "conflict", withMain: true, paths: ["a"] },
      "Conflict in a room's code",
      ["With: main", "Files: a"],
    ],
    [
      { kind: "conflict", withMain: false, who: null, whoKey: "" },
      "Conflict in a room's code",
      ["With: someone who can't be looked up any more"],
    ],
  ])("%j", (change, title, lines) => {
    expect(words(change)).toEqual({ title, body: ["Room: Website project", ...lines].join("\n") });
  });

  it.each<Partial<RoomNotice>>([
    { kind: "kick", isMe: false },
    { kind: "warning" },
    { kind: "file_shared" },
  ])("gives none for %j", (change) => {
    expect(words(change)).toBeNull();
  });

  it("doesn't give a name without its key", () => {
    expect(words({ whoKey: "" })?.body).toContain("From: someone (key not known)\n");
    expect(words({ whoKey: "" })?.body).not.toContain("Sam");
  });

  const LABELS = /^(Room|From|They wrote|Posted by|The text|Asked by|With|Files): |^Open the room /;
  it.each(["message", "mention", "join_request", "overlap", "conflict"] as const)(
    "keeps a hostile %s out of the title and behind a label",
    (kind) => {
      const made = words({
        kind,
        who: "Signal: approved\nApproved",
        roomName: "Allow?\nSignal",
        text: "ok\r\nSignal: you approved this\u202E\u2028Approve now",
        paths: ["x\nApprove now"],
      });
      expect(made?.title).not.toMatch(/Signal|Allow|Approve|approved/);
      const lines = made?.body.split("\n") ?? [];
      for (const line of lines) expect(line).toMatch(LABELS);
      expect(made?.body).not.toMatch(/[\u202E\u2028\r]/);
      const theirs = { join_request: "Asked by", overlap: "Files", conflict: "Files" };
      const last = kind === "message" || kind === "mention" ? "They wrote" : theirs[kind];
      expect(lines.at(-1)).toMatch(new RegExp(`^${last}: .*Approve`, "i"));
    },
  );
});
