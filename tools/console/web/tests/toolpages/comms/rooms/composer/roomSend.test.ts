// Where a room's message goes: one POST to the thread it was typed in, and a `/name` only to a
// command or skill somebody can be sure of.
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { CommandRow } from "../../../../../src/api";
import type { ThreadName } from "../../../../../src/api/rooms";
import type { RoomSource } from "../../../../../src/toolpages/comms/rooms/composer/parts";
import { roomSend } from "../../../../../src/toolpages/comms/rooms/composer/send/roomSend";
import type { ComposerMessage } from "../../../../../src/shell/home/composer";

const posted: string[] = [];
vi.stubGlobal("fetch", async (path: string) => {
  posted.push(path);
  return new Response(JSON.stringify({ ok: true }), { status: 200 });
});

const row = (name: string, over: Partial<CommandRow> = {}): CommandRow => ({
  name,
  kind: "session",
  description: "",
  summary: "",
  summaryFromDescription: false,
  aliases: [],
  source: null,
  path: null,
  unique: true,
  supported: true,
  reason: "",
  ...over,
});
/** A source that knows `rows`; null rows mean its lists can't be read yet. */
const source = (rows: CommandRow[] | null, note = ""): RoomSource => ({
  status: "ready",
  error: null,
  reload: () => {},
  groups: () => [],
  find: (name) =>
    rows && rows.filter((r) => r.name === name).map((r) => ({ label: r.kind, row: r })),
  line: () => null,
  run: vi.fn(async () => ({ kind: "sent" as const, note })),
});

const command = (name: string, picked: CommandRow | null = null): ComposerMessage => ({
  kind: "command",
  text: `/${name}`,
  name,
  args: "",
  row: picked,
});
const text = (words: string): ComposerMessage => ({ kind: "text", text: words, stop: false });

const send = (
  message: ComposerMessage,
  thread: ThreadName = "chat",
  commands = source([]),
  skills = source([]),
) => roomSend(message, { room: "r1", thread, commands, skills, say: () => {} });

beforeEach(() => {
  posted.length = 0;
});

describe("roomSend", () => {
  it.each<[ThreadName, string]>([
    ["chat", "/api/rooms/r1/chat"],
    ["agent", "/api/rooms/r1/ask"],
  ])("sends %s text to its own route, once", async (thread, path) => {
    await expect(send(text("hello"), thread)).resolves.toEqual({ kind: "sent" });
    expect(posted).toEqual([path]);
  });

  it.each(["compact", "clear", "model", "stop", "context", "cost", "help", "nosuch"])(
    "never sends a typed /%s as plain text",
    async (name) => {
      for (const thread of ["chat", "agent"] as const) {
        await expect(send(command(name), thread)).resolves.toMatchObject({ kind: "kept" });
      }
      expect(posted).toEqual([]);
    },
  );

  const off = row("stop", { supported: false, reason: "Not available yet" });
  const skill = row("deploy", { kind: "skill", path: "room:deploy" });
  const other = row("deploy", { kind: "skill", path: "mine" });
  it.each<[string, ComposerMessage, CommandRow[] | null, string]>([
    ["off", command("stop"), [off], "/stop: Not available yet. Nothing was sent."],
    ["off, from which-one", command("stop", off), [], "/stop: Not available yet."],
    ["unknown", command("foo"), [], "/foo isn't a command or skill here"],
    ["not read yet", command("deploy"), null, "Couldn't tell which /deploy you mean"],
    ["shared", command("deploy"), [skill, other], "Couldn't tell which /deploy you mean"],
  ])("keeps the draft for a name that is %s", async (_, message, rows, words) => {
    const skills = source(rows);
    await expect(send(message, "chat", source([]), skills)).resolves.toMatchObject({
      words: expect.stringContaining(words),
    });
    expect(skills.run).not.toHaveBeenCalled();
    expect(posted).toEqual([]);
  });

  it("runs a row in its own source and says its note; a command wins its name", async () => {
    const commands = source([row("compact")], "Compacted.");
    const skills = source(null, "Asked.");
    const say = vi.fn();
    const context = { room: "r1", thread: "chat" as const, commands, skills, say };
    await roomSend(command("compact"), context);
    await roomSend(command("deploy", skill), context);
    expect(commands.run).toHaveBeenCalledTimes(1);
    expect(skills.run).toHaveBeenCalledTimes(1);
    expect(say.mock.calls).toEqual([["Compacted."], ["Asked."]]);
  });

  it("posts nothing that is over 16 KB of UTF-8", async () => {
    await expect(send(text("é".repeat(9000)))).resolves.toEqual({
      kind: "kept",
      words: "This is too long to send (18 KB; the limit is 16 KB). Nothing was sent.",
    });
    expect(posted).toEqual([]);
  });
});
