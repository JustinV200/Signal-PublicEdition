// The dev mock answers in the shapes the parsers read, so the fixtures can't drift from the
// types: every reader and one of each kind of write against it, in process.
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";
import * as api from "../../../src/api/rooms";

// A computed path: the mock is plain JavaScript, outside the type check.
const MOCK = new URL("../../../dev/toolpages/comms/rooms/mock-rooms.mjs", import.meta.url).href;

const events: string[] = [];

interface Sent {
  method?: string;
  body?: string;
}

// Points `fetch` at a fresh mock in `--rooms <state>`. No server: the handler takes its
// request and reply helpers from the caller.
async function start(state: string): Promise<void> {
  const { makeRoomsHandler } = await import(/* @vite-ignore */ MOCK);
  const handle = makeRoomsHandler({ rooms: state });
  const emit = (name: string, data: object) => {
    const event = api.parseRoomEvent(name, JSON.parse(JSON.stringify(data)));
    events.push(event ? name : `unreadable ${name}`);
  };
  vi.stubGlobal("fetch", async (path: string, init: Sent = {}) => {
    let reply = new Response("", { status: 500 });
    const json = (_res: object, status: number, body: object) => {
      reply = new Response(JSON.stringify(body), { status });
    };
    const readJson = async () => JSON.parse(init.body ?? "{}");
    const helpers = { json, readJson, emit, newId: () => "m1" };
    const url = new URL(path, "http://mock");
    await handle({ method: init.method ?? "GET" }, {}, url, helpers);
    return reply;
  });
}

beforeAll(() => start("share-waiting"));
afterAll(() => vi.unstubAllGlobals());

const PARTS = [
  "members",
  "codes",
  "history",
  "files",
  "agent",
  "skills",
  "settings",
  "reports",
  "code",
  "shares",
] as const;

describe("rooms mock", () => {
  it("answers every read in a shape its parser accepts", async () => {
    const list = await api.getRooms();
    expect(list.rooms).toHaveLength(2);
    const id = list.rooms[0].id;
    const detail = await api.getRoom(id, PARTS);
    for (const part of PARTS) expect(detail[part], part).toMatchObject({ ok: true });
    expect(detail.agent).toMatchObject({ data: { threadPct: 34, asks: [{ state: "asking" }] } });
    expect((await api.getThread(id, "chat")).messages.length).toBeGreaterThan(0);
    expect((await api.getThread(id, "agent")).messages.length).toBeGreaterThan(0);
    expect((await api.getRoomsSettings()).email?.address).toBeTruthy();
    expect(await api.getPeople(id)).not.toHaveLength(0);
    expect((await api.getRoomTools()).builtin).not.toHaveLength(0);
    const joining = list.joining[0].room;
    expect((await api.getJoin(joining)).stage).toBe("requested");
    expect((await api.getSummary(joining, "join")).ready).toBe(true);
    expect((await api.getSummary(id, "opt_in")).ready).toBe(true);
    expect((await api.getRoomSkill(id, "triage")).files).toHaveLength(1);
    expect((await api.previewAction(id, "kick")).allowed).toBe(true);
    // The first settings read above found the report still collecting.
    expect(detail.settings).toMatchObject({ data: { optIn: { collecting: true } } });
    const later = await api.getRoom(id, ["settings"]);
    expect(later.settings).toMatchObject({ data: { optIn: { collecting: false } } });
    const bare = await api.getRoom(id);
    // @ts-expect-error no parts were asked, so the type claims none
    expect(bare.members).toBeUndefined();
  });

  it("keeps a recovery code until it is saved with its key", async () => {
    const made = await api.createRoom({
      name: "New",
      mode: "secure",
      email: "a@example.com",
      emailConsent: true,
    });
    if (made.kind !== "done") throw new Error("not made");
    const held = { recoveryCode: made.recoveryCode, recoveryKey: made.recoveryKey };
    expect(await api.readRecoveryCode(made.room)).toMatchObject(held);
    expect(await api.saveRecoveryCode(made.room, "stale")).toEqual({ kind: "done" });
    expect(await api.readRecoveryCode(made.room)).toMatchObject(held);
    await api.saveRecoveryCode(made.room, made.recoveryKey ?? "");
    expect(await api.readRecoveryCode(made.room)).toMatchObject({ recoveryCode: null });
  });

  it("changes its state on a write and says so with readable events", async () => {
    const id = (await api.getRooms()).rooms[0].id;
    const share = (await api.getRoom(id, ["shares"])).shares;
    const first = share?.ok ? share.data.shares[0].id : "";
    expect(await api.allowShare(id, first, "0".repeat(64))).toMatchObject({ code: "not_shown" });
    const shown = await api.reviewShare(id, first);
    if (shown.kind !== "done") throw new Error("no review");
    expect(await api.allowShare(id, first, shown.review.sha256)).toEqual({ kind: "done" });
    expect(await api.createCode(id, 900)).toMatchObject({ kind: "done" });
    const { members } = await api.getRoom(id, ["members"]);
    const jo = members?.ok ? members.data.members.find((m) => m.name === "Jo Park") : undefined;
    const sam = members?.ok ? members.data.members.find((m) => m.name === "Sam Reyes") : undefined;
    expect(await api.setGrants(id, sam?.key ?? "", [])).toMatchObject({ also: [] });
    expect(await api.setGrants(id, jo?.key ?? "", [])).toMatchObject({
      also: [expect.any(String)],
    });
    expect(await api.sendChat(id, "hello")).toMatchObject({ kind: "done" });
    expect(await api.askAgent(id, "why?")).toMatchObject({ kind: "done" });
    expect((await api.getThread(id, "chat")).messages.at(-1)?.text).toBe("hello");
    await vi.waitFor(() => expect(events).toContain("room.notice"), { timeout: 3000 });
    for (const name of ["room.chat", "room.presence", "room.receipt"])
      expect(events).toContain(name);
    expect(events.filter((name) => name.startsWith("unreadable"))).toEqual([]);
  });
});

// One walk per flow a screen follows, each on a fresh mock.
describe("rooms mock flows", () => {
  const confirm = (room: string, summary: string) =>
    api.confirmJoin(room, {
      summary,
      email: "a@example.com",
      emailConsent: true,
      trustConfirm: true,
      optIn: [],
    });
  const summaryHash = async (room: string) => {
    const read = await api.getSummary(room, "join");
    return read.ready ? read.summary.hash : "";
  };

  it("joins by code, waits, cancels, and looks again to ask once more", async () => {
    await start("normal");
    const joined = await api.joinRoom("ABCDE-FGHJKM");
    if (joined.kind !== "done") throw new Error("not joining");
    const room = joined.join.room;
    expect((await api.getSummary(room, "join")).ready).toBe(false);
    const hash = await summaryHash(room);
    expect(await confirm(room, hash)).toMatchObject({ join: { stage: "requested" } });
    expect(await api.cancelJoin(room)).toMatchObject({ outcome: "withdrawn" });
    expect((await api.getJoin(room)).stage).toBe("withdrawn");
    expect(await api.joinRoom("ABCDE-FGHJKM")).toMatchObject({ code: "refused" });
    expect(await confirm(room, await summaryHash(room))).toMatchObject({ kind: "done" });
    expect(await confirm(room, hash)).toMatchObject({ code: "changed_meanwhile" });
  });

  it("opens an invite whose summary matches its card", async () => {
    await start("normal");
    const [invite] = (await api.getRooms()).invites;
    expect(await api.acceptInvite(invite.invite, invite.inviter.key)).toMatchObject({
      kind: "done",
    });
    await api.getSummary(invite.room, "join");
    const read = await api.getSummary(invite.room, "join");
    expect(read).toMatchObject({
      summary: { mode: invite.mode, fullTrustWarning: null, allows: { roomAgent: false } },
    });
  });

  it("answers both summaries with an empty hash when they can't be used", async () => {
    await start("summary-unusable");
    const joined = await api.joinRoom("ABCDE-FGHJKM");
    if (joined.kind !== "done") throw new Error("not joining");
    await api.getSummary(joined.join.room, "join");
    const unusable = { ready: true, summary: { hash: "" } };
    expect(await api.getSummary(joined.join.room, "join")).toMatchObject(unusable);
    const id = (await api.getRooms()).rooms[0].id;
    expect(await api.getSummary(id, "opt_in")).toMatchObject(unusable);
  });

  it("reads a saved report back", async () => {
    await start("normal");
    const id = (await api.getRooms()).rooms[0].id;
    const saved = { files: [{ name: "a.txt", size: 1000 }], ticked: ["files", "information"] };
    const change = { part: "files" as const, on: true, files: ["C:\\a.txt"] };
    expect(await api.saveReport(id, change)).toMatchObject({ optIn: saved });
    const part = (await api.getRoom(id, ["settings"])).settings;
    expect(part).toMatchObject({ data: { optIn: saved } });
    const none = await api.saveReport(id, { nothing: true });
    expect(none).toMatchObject({ optIn: { ticked: [] } });
    // One direction per access call, and a removal leaves the other picks.
    expect(await api.setAccess(id, { addPicks: ["Grep"] })).toMatchObject({
      access: { toolPicks: ["Read", "Grep"] },
    });
    expect(await api.setAccess(id, { removePicks: ["Read"] })).toMatchObject({
      access: { toolPicks: ["Grep"] },
    });
  });
});
