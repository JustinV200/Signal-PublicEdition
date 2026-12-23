// Skills from a room's box: which can run, that a name is only trusted when both lists are
// read, and where each kind of run goes.
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { CommandRow } from "../../../../../src/api";
import type { RoomHead, RoomSkill } from "../../../../../src/api/rooms";
import { useRoomSkills } from "../../../../../src/toolpages/comms/rooms/composer/skills";
import { roomRow } from "../../../../../src/toolpages/comms/rooms/composer/skills/rows";
import { UNSURE_WORDS } from "../../../../../src/rooms/act/settle";
import type { RoomComposerProps } from "../../../../../src/toolpages/comms/rooms/room/types";

const reads = vi.hoisted(() => ({ part: {}, list: {} }));
vi.mock("../../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  useRoomPart: () => reads.part,
}));
vi.mock("../../../../../src/shell/home/composer", async (original) => ({
  ...(await original<object>()),
  useCommandList: () => reads.list,
}));
vi.mock("../../../../../src/state", async (original) => ({
  ...(await original<object>()),
  useStore: () => ({ state: { agents: { tree: { main: { id: "main" } } } } }),
}));

const posted: [string, unknown][] = [];
let isLost = false;
vi.stubGlobal("fetch", async (path: string, init: RequestInit) => {
  posted.push([path, JSON.parse(String(init.body))]);
  if (isLost) throw new TypeError("Failed to fetch");
  const body = path.startsWith("/api/agent") ? { id: "m1" } : { ok: true };
  return new Response(JSON.stringify(body), { status: 200 });
});

const skill = (name: string, over: Partial<RoomSkill> = {}): RoomSkill => ({
  name,
  digest: "d",
  description: "",
  fileCount: 1,
  totalBytes: 1,
  state: "approved",
  problem: null,
  ...over,
});
const mine: CommandRow = { ...roomRow(skill("deploy")), source: "user", path: "C:/s/deploy" };
const whole = (skills: RoomSkill[]) => ({
  data: { available: true, reason: null, autoApprove: false, skills, unchecked: [] },
  error: null,
});

beforeEach(() => {
  posted.length = 0;
  isLost = false;
  reads.part = whole([skill("deploy")]);
  reads.list = { rows: [mine], status: "ready", error: null };
});

/** The hook's source in one room. */
function source(mode = "full_trust", yourMode = mode) {
  let got!: ReturnType<typeof useRoomSkills>;
  const room = { id: "r1", kind: "room", mode, yourMode } as RoomHead;
  function Probe() {
    got = useRoomSkills({ room, thread: "chat" } as RoomComposerProps);
    return null;
  }
  renderToStaticMarkup(<Probe />);
  return got;
}

const run = (row: CommandRow) =>
  source().run({
    kind: "command",
    text: "/deploy the thing",
    name: "deploy",
    args: "the thing",
    row,
  });

describe("room skills", () => {
  it.each<[string, Partial<RoomSkill>, string]>([
    ["approved", {}, ""],
    ["auto approved", { state: "auto_approved" }, ""],
    ["a problem, approved or not", { problem: "a dot file" }, "Not usable: a dot file"],
    ["changed", { state: "changed" }, "Changed since you approved it"],
    ["not approved", { state: "not_approved" }, "Not approved by you yet"],
    ["named like a command", { name: "clear" }, "Same name as a room command"],
    ["spaced, so it types as another", { name: "deploy all" }, "Its name can't be typed as /name"],
  ])("says why a skill that is %s can't run", (_, over, reason) => {
    expect(roomRow(skill("deploy", over))).toMatchObject({ reason, supported: reason === "" });
  });

  it.each<[string, string, string, object, string | undefined]>([
    ["a chat only room", "chat_only", "chat_only", {}, "No room agent in this room"],
    ["a secure room", "secure", "secure", {}, "No room skills in Secure rooms"],
    ["no opt-in", "full_trust", "secure", {}, "Opt in to Full trust to use room skills"],
    [
      "a failed read",
      "full_trust",
      "full_trust",
      { data: null, error: { error: "no daemon" } },
      "Couldn't check the room's skills",
    ],
    ["none", "full_trust", "full_trust", whole([]), "No room skills yet."],
  ])("words the room group for %s", (_, mode, yourMode, part, note) => {
    reads.part = part;
    expect(source(mode, yourMode).groups("skills", "")[0].note).toBe(note);
  });

  it("can't tell what a name means until both lists are read whole", () => {
    expect(
      source()
        .find("deploy")
        ?.map((choice) => choice.label),
    ).toEqual(["Room skill, everyone here sees it", "Your skill, private to you"]);
    for (const part of [
      { data: null, error: null },
      { ...whole([]), error: { error: "stale" } },
      { data: { ...whole([]).data, unchecked: ["skills"] }, error: null },
    ]) {
      reads.part = part;
      expect(source().find("deploy")).toBeNull();
    }
    reads.part = whole([]);
    reads.list = { rows: [], status: "error", error: "no" };
    expect(source().find("deploy")).toBeNull();
  });

  it("asks the room for a room skill and sends yours only to your Main", async () => {
    await expect(run(roomRow(skill("deploy")))).resolves.toMatchObject({ kind: "sent" });
    await expect(run(mine)).resolves.toMatchObject({ kind: "sent" });
    expect(posted).toEqual([
      ["/api/rooms/r1/ask", { text: "/deploy the thing" }],
      [
        "/api/agent/command",
        { agent: "main", name: "deploy", args: "the thing", source: "C:/s/deploy" },
      ],
    ]);
  });

  it("sends nothing for a picked room skill that has since changed", async () => {
    reads.part = whole([skill("deploy", { state: "changed" })]);
    await expect(run(roomRow(skill("deploy")))).resolves.toMatchObject({ kind: "kept" });
    expect(posted).toEqual([]);
  });

  it("is unsure about a lost reply from Main", async () => {
    isLost = true;
    await expect(run(mine)).resolves.toEqual({ kind: "kept", words: UNSURE_WORDS });
  });
});
