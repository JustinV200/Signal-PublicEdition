// The mock's Rooms routes (rooms contract 4.1): every /api/rooms route, plus the Rooms tool
// page's GET page and POST settings, check and chat. Wired in dev/mock-server.mjs before the
// comms handler. The routes are in routes/, the data in data/ and the writes in writes/; writes change the in-memory
// state and emit the matching `room.*` events, so the UI can be clicked through.
//
// Flag (set when starting the mock): `--rooms <state>`, which also shows the Rooms tab.
//   normal        two rooms, an invite, a join waiting on votes (also the default)
//   empty         nothing at all
//   owner         you own the first room
//   unchecked     the first room's full auto, votes and shares couldn't be checked
//   new-owner     the same, with its recovery code waiting to be saved
//   create-unsure           create answers daemon_timeout
//   left          you left the first room
//   full-auto     room full auto is on in the first room
//   dms           a direct message with Sam
//   votes         three join requests, each still waiting on you and Sam
//   needs-you     those, plus an opt-in and waiting shares
//   summary-changed       the room changes between the summary and the first confirm
//   summary-unusable      the summary can't be used (an empty hash)
//   joined-after-cancel   a cancelled request is voted in anyway
//   held-deletes  20 deleted files in the first room wait for you
//   daemon-down   every route answers 502 daemon_down
//   daemon-stops  the first read is good, then as daemon-down
//   no-link | removed | ended | below-mode      the rooms' standing
//   unknown-standing                            the standing couldn't be read
//   joining       one joining row per stage
//   code-wrong | code-closed | unreachable      POST join is refused that way
//                         (unreachable: accepting an invite too)
//   denied-dialog | busy-dialog                 routes with a desktop dialog are denied / busy
//   not-built     routes the daemon doesn't have yet answer 501 not_built
//   share-waiting a text, a binary and a hidden-character share waiting in the first room
//   hostile       names, messages and paths with markup, links, bidi and 200-character names
//   lookalike     names that copy the console's own words, and a short right-to-left one
//   lookalike-marks  names that copy its marks too, for rooms and a person
//   same-name     two people with one name: an invite and two DMs
//   many          enough rooms for the list to scroll
//   thread-chat   seven members, runs, a mention, Persian, notes, three kinds of seen, two typing
//   thread-typing-one | thread-typing-many      the same with one and with four typing
//   thread-agent  every kind of the agent thread, every working state, two code warnings
//   thread-long   420 chat messages, two skipped, 12 unread
//   thread-live   as thread-long, and Sam posts every 2 s once the room is watched
//   thread-times  times that go back, repeat, are far off or missing; `placedAt`, lost after 5 s
//   thread-empty  both threads empty, after a Clear
//   thread-error | thread-stops   thread reads answer 502: all, or all but the first
//   thread-hostile                hostile names and texts in every place a member's words show
//   files-none | files-many | files-odd | moved-down     the Files tab
//   settings-member | settings-manager | settings-odd | settings-dormant | full-auto-picks
//   settings-unchecked | settings-old             settings and skills not read, or read once
//   sharing-on | sharing-off | relay-on | relay-cap | relay-bad | report-full | report-big
//   code | code-empty | code-secure              the Code tab: full, nothing linked, a Secure room
//   shares-waiting | shares-binary               three waiting files, or only the binary one
//   skills-none | skills-off | skill-hostile | skill-changed | skill-taken
//   dm-open | dm-waiting | dm-ended | dm-blocked      a direct message with Sam, so
//   dm-asked | dm-folder                              Sam said yes to a folder, or both did
//   dm-request                                        Priya asks to message you
//   opt-in | opt-in-sharing-on                    Full trust, and you haven't opted in
//   deletes-partial                               with held deletes: only half are sent
//   busy-daemon                                   room writes answer 400 `busy`
//   notices       1.5 s after the first read: a message, a mention and a join request notice
// `--page-state empty|error|stale|loading` bends the tool page's view, as for the other tools.
// `--phone` (with any state) refuses the rooms routes and room parts the phone door refuses.
import { DAEMON_DOWN } from "./data/scenarios.mjs";
import { makeRoom, makeState } from "./data/state.mjs";
import { me, updateMember } from "./data/roles.mjs";
import { read, sendShareFile } from "./routes/read.mjs";
import { toolRoute } from "./routes/tool-page.mjs";
import { write } from "./routes/write.mjs";

const PAGE_PATH = /^\/api\/tools\/rooms\/(page|settings|check|chat)$/;

// The room `create` makes: empty, with you as its owner and only member.
function addRoom(state, id, name, mode) {
  const blank = { chat: [], agent: [], files: [], repos: [], warnings: [] };
  const room = makeRoom(id, name, { ...blank, mode });
  const you = me(room);
  updateMember(room, you.key, { role: "owner", mode, optedIn: true, optInText: null });
  room.members = [me(room)];
  state.rooms.push(room);
}

// What every write handler gets: the state, the events it can send and what was shown.
function makeContext(scenario, pageState) {
  const state = makeState(scenario);
  // Where the events go: the mock's stream, known from the first request on.
  const stream = { send: () => {} };
  const emit = (name, data) => stream.send(name, { id: state.newId(), ...data });
  return {
    state,
    pageState,
    viewReads: 0,
    stream,
    emit,
    shown: new Map(),
    changed: (room, parts) => emit("room.changed", { room, parts }),
    later: (ms, run) => setTimeout(run, ms).unref(),
    addRoom: (id, name, mode) => addRoom(state, id, name, mode),
  };
}

// The only rooms routes the phone door has, and the only parts of a room it gives
// (server/remote/rooms.py). `/api/rooms/people` and the like aren't room ids, so they are 404.
const ROOM = "/api/rooms/[0-9a-f]{64}";
const PHONE_ROUTES = [
  /^GET \/api\/rooms$/,
  new RegExp(`^GET ${ROOM}(/thread)?$`),
  new RegExp(`^POST ${ROOM}/(watch|chat|read)$`),
];
const PHONE_PARTS = ["head", "members", "agent"];

/** What the phone door refuses this request with; null when it takes it. */
function phoneRefusal(method, url) {
  const request = `${method} ${url.pathname}`;
  if (!PHONE_ROUTES.some((route) => route.test(request)))
    return { status: 404, body: { error: "no such route" } };
  const parts = url.searchParams.get("parts")?.split(",") ?? [];
  if (parts.every((part) => PHONE_PARTS.includes(part))) return null;
  return { status: 403, body: { error: "That part is only on the PC.", code: "refused" } };
}

function answer(res, json, reply, isWrite) {
  if (reply === null) return json(res, 404, { error: "no such route" });
  if (reply.status) return json(res, reply.status, reply.body);
  if (reply.denied) return json(res, 200, reply.denied);
  // The preview is a read sent as a POST: no `ok`.
  json(res, 200, isWrite ? { ok: true, ...reply } : reply);
}

// `--rooms notices`: what the bridge sends for three new things in the first room.
function sendNotices(ctx) {
  const room = ctx.state.rooms[0];
  const base = { room: room.id, roomName: room.name, who: "Sam", whoKey: "5B0D 7A11", at: "" };
  const flags = { paths: [], morePaths: false, withMain: null, isMe: false };
  for (const [kind, text, thread] of [
    ["message", "the build is green", "chat"],
    ["mention", "@you can you look?", "agent"],
    ["join_request", "", null],
  ])
    ctx.emit("room.notice", { ...base, ...flags, kind, text, thread });
}

async function roomsRoute(ctx, req, res, url, { json, readJson }) {
  const { scenario } = ctx.state;
  if (scenario === "daemon-down" || (scenario === "daemon-stops" && ctx.viewReads > 1))
    return json(res, DAEMON_DOWN.status, DAEMON_DOWN.body);
  if (req.method === "GET") {
    if (!sendShareFile(ctx, res, json, url)) answer(res, json, read(ctx, url), false);
    return;
  }
  const body = await readJson(req);
  answer(res, json, write(ctx, url.pathname, body), !url.pathname.endsWith("/preview"));
}

/** The handler for the rooms routes, started from the mock's `args`. */
export function makeRoomsHandler(args) {
  const scenario = typeof args.rooms === "string" ? args.rooms : "normal";
  const ctx = makeContext(scenario, args["page-state"] ?? "normal");
  const isPhone = Boolean(args.phone);
  return async function handleRooms(req, res, url, helpers) {
    ctx.stream.send = helpers.emit;
    const isRooms = url.pathname === "/api/rooms" || url.pathname.startsWith("/api/rooms/");
    const refusal = isPhone && isRooms ? phoneRefusal(req.method, url) : null;
    if (refusal) {
      helpers.json(res, refusal.status, refusal.body);
      return true;
    }
    const tool = PAGE_PATH.exec(url.pathname);
    // Home reads the tool page, the Rooms page the list: either one starts the clock.
    const isRead = tool?.[1] === "page" || url.pathname === "/api/rooms";
    if (scenario === "notices" && isRead && !ctx.hasNoticed) {
      ctx.hasNoticed = true;
      ctx.later(1500, () => sendNotices(ctx));
    }
    if (tool) await toolRoute(ctx, req, res, url, tool[1], helpers);
    else if (isRooms) await roomsRoute(ctx, req, res, url, helpers);
    else return false;
    return true;
  };
}
