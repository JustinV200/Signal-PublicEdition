// The rooms mock's GET routes (contract 4.2). Dev only.
import * as page from "../data/page.mjs";
import { named, PEOPLE } from "../data/parts.mjs";
import { DAEMON_DOWN, NOT_BUILT } from "../data/scenarios.mjs";
import { addJoined } from "../data/state.mjs";
import { summary } from "../data/summary.mjs";
import { head, listing, PART_DATA } from "../data/views.mjs";
import { shareBytes } from "../writes/extras.mjs";

export const ROOM_PATH = /^\/api\/rooms\/([^/]+)(?:\/([a-z-]+))?$/;
const ROOM_ID = /^[0-9a-f]{64}$/;
const SHARE_FILE = /^\/api\/rooms\/([0-9a-f]{64})\/share-file$/;
const PAGE_LIMIT = 50;
const UNBUILT_PARTS = ["agent", "shares"];
// The parts behind what `--rooms unchecked` couldn't check: full auto and the waiting shares.
const UNCHECKED_PARTS = ["agent", "shares"];

export const NO_ROOM = {
  status: 404,
  body: { error: "That room isn't on this PC.", code: "no_room" },
};

const findRoom = (ctx, id) => ctx.state.rooms.find((room) => room.id === id);

function detail(ctx, room, query) {
  const asked = (query.get("parts") ?? "head").split(",");
  if (asked.some((name) => name !== "head" && !Object.hasOwn(PART_DATA, name)))
    return { status: 400, body: { error: "bad parts", code: "bad_request" } };
  const part = (name) => {
    if (ctx.state.scenario === "not-built" && UNBUILT_PARTS.includes(name))
      return { ok: false, error: NOT_BUILT.body.error, code: NOT_BUILT.body.code };
    if (room.unchecked && UNCHECKED_PARTS.includes(name))
      return { ok: false, error: "The rooms daemon didn't answer." };
    // `settings-old`: the settings read is good once, then fails.
    if (name === "settings" && ctx.state.scenario === "settings-old") {
      room.settingsReads = (room.settingsReads ?? 0) + 1;
      if (room.settingsReads > 1) return { ok: false, error: "The rooms daemon didn't answer." };
    }
    return { ok: true, data: PART_DATA[name](room) };
  };
  const extra = asked.filter((name) => name !== "head").map((name) => [name, part(name)]);
  return { head: head(room), ...Object.fromEntries(extra) };
}

// `--rooms thread-error` fails every thread read; `thread-stops` all but each thread's first.
function threadFailure(ctx, room, query) {
  if (ctx.state.scenario === "thread-error") return DAEMON_DOWN;
  if (ctx.state.scenario !== "thread-stops") return null;
  const key = `${room.id} thread ${query.get("thread")}`;
  if (ctx.shown.has(key)) return DAEMON_DOWN;
  ctx.shown.set(key, true);
  return null;
}

// Seen lines: the state's own for chat, else one reader of the page's newest message.
function seenOn(room, query, messages) {
  if (room.seen && query.get("thread") !== "agent") return room.seen;
  const last = messages.at(-1);
  const other = room.members.find((m) => !m.you);
  return last && other ? [{ hash: last.hash, readers: [named(other)] }] : [];
}

// The newest `limit` messages older than `before`; `next` asks for the ones before those.
function threadPage(ctx, room, query) {
  const failure = threadFailure(ctx, room, query);
  if (failure) return failure;
  const all = query.get("thread") === "agent" ? room.agent : room.chat;
  const before = query.get("before");
  const end = before ? all.findIndex((m) => m.hash === before) : all.length;
  const older = all.slice(0, Math.max(end, 0));
  const messages = older.slice(-Number(query.get("limit") ?? PAGE_LIMIT));
  const next = messages.length < older.length ? messages[0].hash : null;
  const seen = seenOn(room, query, messages);
  const unchecked = room.unchecked ? ["seen"] : [];
  return { messages, next, skipped: room.skipped ?? 0, seen, unchecked };
}

// What a join remembers for the mock's own use (what the summary will say, how often it was
// read once cancelled) stays out of replies.
const HIDDEN = ["about", "cancelledReads"];
export const shown = (join) =>
  Object.fromEntries(Object.entries(join).filter(([key]) => !HIDDEN.includes(key)));

// A join's state. In `joined-after-cancel` the members' vote lands after a cancel, so the
// second read of the withdrawn join finds you joined.
function joinRead(ctx, join) {
  if (ctx.state.scenario === "joined-after-cancel" && join.stage === "withdrawn") {
    join.cancelledReads = (join.cancelledReads ?? 0) + 1;
    if (join.cancelledReads > 1) {
      Object.assign(join, { stage: "joined", votes: null, text: "You're in." });
      addJoined(ctx.state, join);
      ctx.changed(null, ["list"]);
    }
  }
  return shown(join);
}

// In `summary-unusable` the hash is empty: the daemon sent something the console can't show.
const unusable = (ctx) => (ctx.state.scenario === "summary-unusable" ? { hash: "" } : {});

// Asking for a summary that hasn't arrived says "not yet"; the next poll has it.
function joinSummary(ctx, join) {
  if (!join) return NO_ROOM;
  if (join.ready)
    return summary({ room: join.room, name: join.name, ...join.about, ...unusable(ctx) });
  join.ready = true;
  return { ready: false, text: "The room's details haven't arrived yet." };
}

// The opt-in summary of a room you're in.
const optInSummary = (ctx, room) =>
  summary({
    ...unusable(ctx),
    room: room.id,
    name: room.name,
    mode: room.mode,
    members: room.members.map((m) => (m.you ? PEOPLE.you : m)),
  });

// GET /api/rooms/{room}[/verb].
function readRoom(ctx, id, verb, query) {
  const join = ctx.state.joins.find((j) => j.room === id);
  if (verb === "join") return join ? joinRead(ctx, join) : NO_ROOM;
  if (verb === "summary" && query.get("for") === "join") return joinSummary(ctx, join);
  const room = findRoom(ctx, id);
  if (!room) return NO_ROOM;
  if (verb === undefined) return detail(ctx, room, query);
  if (verb === "summary") return optInSummary(ctx, room);
  if (verb === "thread") return threadPage(ctx, room, query);
  if (verb !== "skill") return null;
  // Approving needs the review to have been opened (Amendment 5).
  ctx.shown.set(`${room.id} skill ${query.get("name")}`, true);
  return page.skillReview(room, query.get("name"));
}

/** A JSON read's answer, a `{status, body}` refusal, or null for no such route. */
export function read(ctx, url) {
  if (url.pathname === "/api/rooms") return listing(ctx.state);
  if (url.pathname === "/api/rooms/settings") return ctx.state.settings;
  if (url.pathname === "/api/rooms/people") return page.people(ctx.state);
  if (url.pathname === "/api/rooms/tools")
    return ctx.state.scenario === "not-built" ? NOT_BUILT : page.tools();
  const match = ROOM_PATH.exec(url.pathname);
  if (!match) return null;
  if (!ROOM_ID.test(match[1])) return NO_ROOM;
  return readRoom(ctx, match[1], match[2], url.searchParams);
}

/** Streams a waiting share's bytes; false when `url` isn't the share-file route. */
export function sendShareFile(ctx, res, json, url) {
  const match = SHARE_FILE.exec(url.pathname);
  if (!match) return false;
  const id = url.searchParams.get("share");
  const share = findRoom(ctx, match[1])?.shares.find((s) => s.id === id);
  if (ctx.state.scenario === "not-built") json(res, NOT_BUILT.status, NOT_BUILT.body);
  else if (!share) json(res, 404, { error: "That share is gone.", code: "refused" });
  else {
    res.writeHead(200, {
      "content-type": "application/octet-stream",
      "content-disposition": `attachment; filename="share-${share.id.slice(0, 8)}.bin"`,
    });
    res.end(shareBytes(share));
  }
  return true;
}
