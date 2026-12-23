// The room commands: who may run each, and that only a Yes clears, once, with no Retry when the
// reply is lost.
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { RoomHead } from "../../../../../src/api/rooms";
import { useRoomCommands } from "../../../../../src/toolpages/comms/rooms/composer/commands";
import { createAsk } from "../../../../../src/toolpages/comms/rooms/composer/commands/ask";
import { commandRows } from "../../../../../src/toolpages/comms/rooms/composer/commands/rows";
import { runRoomCommand } from "../../../../../src/toolpages/comms/rooms/composer/commands/run";
import type { RoomSource } from "../../../../../src/toolpages/comms/rooms/composer/parts";
import { roomSend } from "../../../../../src/toolpages/comms/rooms/composer/send/roomSend";
import { UNSURE_WORDS } from "../../../../../src/rooms/act/settle";
import type { RoomComposerProps } from "../../../../../src/toolpages/comms/rooms/room/types";

vi.mock("../../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  useRoomPart: () => ({ data: { enabled: true }, error: null }),
}));

const posted: string[] = [];
let reply = () => new Response(JSON.stringify({ ok: true }), { status: 200 });
vi.stubGlobal("fetch", async (path: string) => {
  posted.push(path);
  return reply();
});

beforeEach(() => {
  posted.length = 0;
  reply = () => new Response(JSON.stringify({ ok: true }), { status: 200 });
});

/** The hook's source for one person in one room. */
function source(
  mode: string,
  canAct: object,
  ownerBlockedWhy: string | null = null,
  kind = "room",
) {
  let got!: ReturnType<typeof useRoomCommands>;
  const room = { id: "r1", kind, mode, you: { canAct } } as RoomHead;
  function Probe() {
    got = useRoomCommands({ room, blockedWhy: null, ownerBlockedWhy } as RoomComposerProps);
    return null;
  }
  renderToStaticMarkup(<Probe />);
  return got;
}

const rows = commandRows({
  hasAgent: true,
  reasons: { compact: null, clear: null },
  canSettings: true,
});
const run = (name: string, ask: () => Promise<boolean>, args = "") =>
  runRoomCommand(
    {
      kind: "command",
      text: `/${name} ${args}`,
      name,
      args,
      row: rows.find((row) => row.name === name)!,
    },
    { room: "r1", rows, ask },
  );
const yes = async () => true;
const noAgentWords = "No room agent in this room";

describe("room commands", () => {
  const all = { clear: true, settings: true };
  const none = { clear: false, settings: false };
  const noAgent = "No room agent in this room";
  const mayNot = "Only the owner, or a manager allowed to clear";
  const noSettings = "Owner, managers or settings grant only";
  it.each<[string, string, object, string | null, string[]]>([
    ["no agent", "chat_only", all, null, [noAgent, noAgent, noAgent]],
    ["a plain member", "full_trust", none, null, ["", mayNot, noSettings]],
    ["a manager who may clear", "full_trust", all, null, ["", "", ""]],
    ["an unsaved recovery code", "full_trust", all, "Save it first", ["", "Save it first", ""]],
  ])("greys what %s can't run", (_, mode, canAct, ownerWhy, reasons) => {
    const commands = source(mode, canAct, ownerWhy);
    const reasonOf = (name: string) => commands.find(name)?.[0].row.reason;
    expect(["compact", "clear", "model"].map(reasonOf)).toEqual(reasons);
    expect(["stop", "context", "cost"].map(reasonOf)).toEqual(
      Array(3).fill(mode === "chat_only" ? noAgent : "Not available yet"),
    );
  });

  it("lists none in a direct message, and keeps a typed one instead of sending it", async () => {
    const commands = source("chat_only", {}, null, "dm");
    expect(commands.groups("slash", "")).toEqual([]);
    const skills = { find: () => [] } as unknown as RoomSource;
    const context = { room: "d1", thread: "chat" as const, commands, skills, say: () => {} };
    const typed = { kind: "command" as const, text: "/compact", name: "compact", args: "" };
    const sent = await roomSend({ ...typed, row: null }, context);
    expect(sent).toEqual({ kind: "kept", words: `/compact: ${noAgentWords}. Nothing was sent.` });
    expect(posted).toEqual([]);
  });

  it("keeps the draft and posts nothing after No", async () => {
    const ask = createAsk(() => {});
    const ran = run("clear", ask.open);
    expect(posted).toEqual([]);
    ask.answer(false);
    await expect(ran).resolves.toEqual({ kind: "kept", words: null });
    expect(posted).toEqual([]);
  });

  it("clears once for one Yes, however often it is pressed", async () => {
    const ask = createAsk(() => {});
    const ran = run("clear", ask.open);
    ask.answer(true);
    ask.answer(true);
    await expect(ran).resolves.toMatchObject({ kind: "sent" });
    expect(posted).toEqual(["/api/rooms/r1/clear"]);
  });

  it.each(["compact", "clear"])("posts nothing for /%s with words after it", async (name) => {
    const ask = vi.fn(yes);
    await expect(run(name, ask, "now")).resolves.toEqual({
      kind: "kept",
      words: `/${name} takes nothing after it. Nothing was sent.`,
    });
    expect(ask).not.toHaveBeenCalled();
    expect(posted).toEqual([]);
  });

  it("is unsure about a lost reply to Clear, and doesn't throw it into a Retry", async () => {
    reply = () =>
      new Response(JSON.stringify({ error: "timed out", code: "daemon_timeout" }), { status: 502 });
    await expect(run("clear", yes)).resolves.toEqual({ kind: "kept", words: UNSURE_WORDS });
    expect(posted).toHaveLength(1);
  });
});
