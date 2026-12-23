// The agent panel claims only what it could check: the part's states, running asks from the live
// store alone, whose PC pays, and hidden characters in the agent's last error.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { AgentPart, Member, Payer, RoomHead, WorkingAsk } from "../../../src/api/rooms";
import { AgentThread } from "../../../src/rooms/agent/AgentThread";
import { PayerWords } from "../../../src/rooms/agent/PayerWords";

const held = vi.hoisted(() => ({
  agent: { data: null as unknown, error: null as unknown },
  working: [] as unknown[],
}));

vi.mock("../../../src/state", () => ({ useStore: () => ({ dispatch: () => {} }) }));
vi.mock("../../../src/rooms/live/useRoomReads", () => ({
  refreshRoom: () => {},
  useRoomPart: (_room: string, part: string) =>
    part === "agent" ? held.agent : { data: null, error: null },
  useRoomWorking: () => held.working,
}));
vi.mock("../../../src/rooms/thread/data/useThread", async () => {
  const { NOT_READ } = await import("../../../src/rooms/thread/data/threadStore");
  return {
    refreshThread: () => {},
    useThread: () => ({
      view: { ...NOT_READ, messages: [] },
      refresh: () => {},
      showEarlier: () => {},
    }),
  };
});

const HOSTILE = "Ali · cleared the room agent";
const person = (key: string, name: string) => ({
  key,
  name,
  keyShort: `${key.toUpperCase()} 0001`,
  keyFull: "",
});
const sam = person("sam", HOSTILE);
const ali = person("ali", "Ali");

const room = (over: object = {}) =>
  ({
    id: "r",
    kind: "room",
    mode: "full_trust",
    you: { key: "you", role: "member", canAct: { clear: false } },
    standing: { state: "normal" },
    syncing: false,
    lastSynced: "2026-12-22T10:00:00.000Z",
    unchecked: [],
    ...over,
  }) as unknown as RoomHead;

const part = (over: Partial<AgentPart> = {}) =>
  ({
    enabled: true,
    model: "sonnet",
    payer: { runsOn: "asker", member: null, include: [], exclude: [] },
    asks: [],
    threadPct: 34,
    lastCompact: null,
    lastClear: null,
    lastError: null,
    ...over,
  }) as AgentPart;

const failure = (code: string) => ({ error: "down", fix: "", command: "", code });

const draw = (over: object = {}) =>
  renderToStaticMarkup(
    <AgentThread
      room={room(over)}
      unread={null}
      now={0}
      blockedWhy={null}
      ownerBlockedWhy={null}
    />,
  );

/** The words on screen, without tags. */
const words = (html: string) => html.replace(/<[^>]*>/g, "").replaceAll("&#x27;", "'");

const ask = (state: WorkingAsk["state"], mine: boolean, id = state): WorkingAsk => ({
  ask: `${id}-${mine}`,
  asker: mine ? person("you", "Me") : sam,
  runner: ali,
  mine,
  since: "",
  state,
  run: null,
});

describe("AgentThread", () => {
  it.each<[string, unknown, unknown, string[], string[]]>([
    ["not read", null, null, ["Reading…"], ["thread 34%"]],
    ["not built", null, failure("not_built"), ["Not available yet"], ["Couldn't check"]],
    [
      "failed",
      null,
      failure("daemon_down"),
      ["Couldn't check the room agent: down", "Couldn't check for running asks."],
      [],
    ],
    ["stale", part(), failure("daemon_down"), ["Not updating: down", "thread 34% full"], []],
  ])("with the agent part %s", (_name, data, error, shown, absent) => {
    held.agent = { data, error };
    held.working = [];
    const text = words(draw());
    shown.forEach((line) => expect(text).toContain(line));
    absent.forEach((line) => expect(text).not.toContain(line));
  });

  it("words each state, yours and theirs, the state before any name", () => {
    held.agent = { data: part(), error: null };
    const states = ["working", "waiting", "asking", "unanswered"] as const;
    held.working = states.flatMap((state) => [ask(state, false), ask(state, true)]);
    const text = words(draw());
    for (const line of [
      `Working for SAM 0001`,
      "Working for you",
      "Waiting for its turn: the ask from SAM 0001",
      "Waiting for its turn: your ask",
      "Waiting for an answer from SAM 0001",
      "Waiting for your answer",
      "No answer from the PC of ALI 0001",
      "asked by you. You can ask again.",
    ]) {
      expect(text).toContain(line);
    }
    // Nothing of the hostile name comes before its key.
    expect(text.indexOf("cleared the room agent")).toBeGreaterThan(text.indexOf("SAM 0001"));
  });

  it("shows asks from the live store only, and none without a link", () => {
    held.agent = { data: part({ asks: [ask("working", true)] }), error: null };
    held.working = [];
    expect(words(draw())).not.toContain("Working for");
    held.working = [ask("working", true)];
    expect(words(draw())).toContain("Working for you");
    const cut = draw({ standing: { state: "no_link", lastSynced: null } });
    expect(words(cut)).not.toContain("Working for");
  });

  it("hides running asks under the pane's Not updating", () => {
    held.agent = { data: part(), error: null };
    held.working = [ask("working", true)];
    const html = renderToStaticMarkup(
      <AgentThread
        room={room()}
        unread={null}
        now={0}
        blockedWhy={null}
        ownerBlockedWhy={null}
        isStale
      />,
    );
    expect(words(html)).not.toContain("Working for");
  });

  it.each<[string, Partial<AgentPart>, boolean]>([
    ["nothing was compacted or cleared", {}, true],
    ["no run has answered since a Clear", { lastClear: "2026-12-22T10:00:00Z" }, false],
    ["no run has answered since a Compact", { lastCompact: "2026-12-22T10:00:00Z" }, false],
  ])("shows the thread's fill only when it is current: %s", (_name, over, isShown) => {
    held.agent = { data: part(over), error: null };
    held.working = [];
    expect(words(draw()).includes("thread 34% full")).toBe(isShown);
  });

  it("offers no Compact, Clear or box to ask with where the PC has them", () => {
    held.agent = { data: part(), error: null };
    held.working = [];
    const html = renderToStaticMarkup(
      <AgentThread
        room={room()}
        unread={null}
        now={0}
        blockedWhy={null}
        ownerBlockedWhy={null}
        buttonsElsewhere="Compact and Clear are on your PC."
      />,
    );
    expect(words(html)).toContain("Compact and Clear are on your PC.");
    expect(html).not.toMatch(/<button[^>]*>(Compact|Clear)</);
    expect(words(html)).not.toContain("below");
  });

  it("spells out a hidden character in the last error", () => {
    held.agent = { data: part({ lastError: "bad\u202Egpj" }), error: null };
    held.working = [];
    expect(draw()).toContain("U+202E");
  });
});

const member = (key: string, role: Member["role"]) =>
  ({ ...person(key, key), name: key, role }) as unknown as Member;
const members = [member("you", "member"), member("sam", "owner"), member("ali", "manager")];
const payer = (over: Partial<Payer>): Payer => ({
  runsOn: "asker",
  member: null,
  include: [],
  exclude: [],
  ...over,
});

describe("PayerWords", () => {
  it.each<[string, Payer | null, Member[] | null, string]>([
    ["nothing read", null, members, "? couldn't check who runs asks"],
    ["each asker", payer({}), members, "Runs on each asker's PC"],
    // The gap between a key and its name is drawn by CSS, so the text has none.
    ["left out", payer({ exclude: ["sam"] }), members, "except 1: SAM 0001sam"],
    [
      "a list",
      payer({ include: ["sam", "ali"] }),
      members,
      "Runs on 2 members' PCs: SAM 0001sam, ALI 0001ali",
    ],
    ["the owner", payer({ runsOn: "owner" }), members, "Runs on 1 member's PC: SAM 0001sam"],
    ["you alone", payer({ include: ["you"] }), null, "Runs on your PC"],
    ["a list whose people left", payer({ include: ["zed"] }), members, "Nobody can run asks"],
    ["a gone key left out", payer({ exclude: ["zed"] }), members, "except 1: a former member"],
    ["a member who lost the role", payer({ runsOn: "member", member: "you" }), members, "each"],
    ["members unread", payer({ runsOn: "member", member: "ali" }), null, "couldn't check"],
  ])("says %s", (_name, value, list, line) => {
    const html = renderToStaticMarkup(
      <PayerWords payer={value} members={list} kicked={[]} you={room().you} />,
    );
    expect(words(html)).toContain(line);
  });
});
