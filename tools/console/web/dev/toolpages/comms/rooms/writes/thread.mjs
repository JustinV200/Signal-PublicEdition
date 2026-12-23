// Chat, asks, typing and read marks on one room, with the live events they cause. Dev only.
import { PEOPLE, message, named } from "../data/parts.mjs";

const TYPING_MS = 800;
const REPLY_MS = 1500;

function post(ctx, room, thread, said) {
  room[thread].push(said);
  room.lastActivity = said.at;
  ctx.emit(`room.${thread}`, { room: room.id, message: said });
}

function typing(ctx, room, people) {
  ctx.emit("room.typing", { room: room.id, people });
}

function working(ctx, room) {
  ctx.emit("room.working", { room: room.id, asks: room.asks });
}

const now = () => new Date().toISOString();

const WATCH_DELAY_MS = 300;

// Sam posts every `liveEveryMs`, for `--rooms thread-live`.
function keepPosting(ctx, room, n = 1) {
  ctx.later(room.liveEveryMs, () => {
    const hash = ctx.state.newId();
    post(ctx, room, "chat", message(hash, PEOPLE.sam, "chat", `Live ${n}`, { at: now() }));
    keepPosting(ctx, room, n + 1);
  });
}

// What a state does once someone first watches a room: who is typing, live messages, a late
// change of time (no event says so) and, for `thread-stops`, the event that reads again.
function onFirstWatch(ctx, room) {
  if (room.isWatched) return;
  room.isWatched = true;
  ctx.later(WATCH_DELAY_MS, () => {
    if (room.typing) typing(ctx, room, room.typing);
    if (ctx.state.scenario === "thread-stops") ctx.changed(room.id, ["thread"]);
  });
  if (room.liveEveryMs) keepPosting(ctx, room);
  const placed = ctx.state.placedUntil;
  if (placed) ctx.later(placed.ms, () => (placed.message.placedAt = null));
}

// What another member's PC causes after your message: they're online, have read it, and a
// notification about them.
function samReacts(ctx, room, said) {
  const sam = named(PEOPLE.sam);
  const members = room.members.map((m) => ({
    key: m.key,
    online: m.online,
    lastSeen: m.online ? now() : m.lastSeen,
  }));
  ctx.emit("room.presence", { room: room.id, members });
  const seen = [{ hash: said.hash, readers: [sam] }];
  ctx.emit("room.receipt", { room: room.id, thread: "chat", seen });
  ctx.emit("room.notice", {
    room: room.id,
    roomName: room.name,
    kind: "mention",
    who: sam.name,
    at: now(),
    text: "@Ali Khan seen, thanks.",
    paths: [],
    morePaths: false,
    withMain: null,
    isMe: false,
  });
}

export const THREAD_WRITES = {
  chat(ctx, room, body) {
    const said = message(ctx.state.newId(), PEOPLE.you, "chat", String(body.text ?? ""), {
      at: now(),
    });
    post(ctx, room, "chat", said);
    const reply = { hash: said.hash, at: said.at };
    // Nobody else there to hear from.
    if (!room.members.some((m) => m.key === PEOPLE.sam.key)) return reply;
    typing(ctx, room, [named(PEOPLE.sam)]);
    ctx.later(TYPING_MS, () => {
      typing(ctx, room, []);
      samReacts(ctx, room, said);
    });
    return reply;
  },
  ask(ctx, room, body) {
    const runner = named(PEOPLE.you);
    const said = message(ctx.state.newId(), PEOPLE.you, "ask", String(body.text ?? ""), {
      at: now(),
      runner,
    });
    post(ctx, room, "agent", said);
    const ask = { ask: said.hash, asker: runner, runner, mine: true, since: said.at };
    room.asks.push({ ...ask, state: "working", run: ctx.state.newId() });
    working(ctx, room);
    ctx.later(REPLY_MS, () => {
      // Stopped meanwhile: no reply.
      if (!room.asks.some((a) => a.ask === said.hash)) return;
      room.asks = room.asks.filter((a) => a.ask !== said.hash);
      const reply = message(ctx.state.newId(), PEOPLE.you, "reply", "Looks **fine** from here.", {
        at: now(),
        ask: said.hash,
        asker: runner,
      });
      post(ctx, room, "agent", reply);
      working(ctx, room);
    });
    return { hash: said.hash, runner: runner.key };
  },
  stop(ctx, room, body) {
    const isStopped = (a) => a.mine && (!body.ask || a.ask === body.ask);
    const stopped = room.asks.some(isStopped);
    room.asks = room.asks.filter((a) => !isStopped(a));
    working(ctx, room);
    return { stopped };
  },
  // Neither resets `threadPct`: the daemon saves it only as a run starts.
  compact(ctx, room) {
    Object.assign(room, { lastCompact: now() });
    // The daemon puts both notes in chat.
    const said = message(ctx.state.newId(), PEOPLE.you, "compact", null, { at: room.lastCompact });
    post(ctx, room, "chat", said);
    ctx.changed(room.id, ["agent"]);
    return {};
  },
  clear(ctx, room) {
    Object.assign(room, { agent: [], lastClear: now() });
    const said = message(ctx.state.newId(), PEOPLE.you, "clear", null, { at: room.lastClear });
    post(ctx, room, "chat", said);
    ctx.changed(room.id, ["thread", "agent"]);
    return {};
  },
  "agent-info": (ctx, room, body) => ({ text: `The room's ${body.what}: nothing to report.` }),
  read(ctx, room, body) {
    room.unread = { ...room.unread, [body.thread]: 0, mentions: 0 };
    ctx.emit("room.unread", { room: room.id, unread: room.unread });
    return {};
  },
  typing: () => ({}),
  watch(ctx, room) {
    onFirstWatch(ctx, room);
    return {};
  },
};
