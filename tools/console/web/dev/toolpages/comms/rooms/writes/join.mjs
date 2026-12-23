// The writes that aren't about one room you're in: create, join, invites and settings. Each
// returns what the route adds to `{ok: true}`, or a `{status, body}` refusal. Dev only.
import { JOIN_REFUSALS } from "../data/scenarios.mjs";
import { at, hex, PEOPLE, person } from "../data/parts.mjs";
import { makeDm } from "../data/state.mjs";
import { codeMembers, SUMMARY_HASH } from "../data/summary.mjs";
import { shown } from "../routes/read.mjs";

const joinState = (room, name, stage, text) => ({
  room,
  name,
  stage,
  // The room's log hasn't arrived at `summary`; the first poll finds it has.
  ready: stage !== "summary",
  votes: stage === "requested" ? { approved: [], waitingOn: [PEOPLE.dana] } : null,
  newMembers: [],
  deniedBy: null,
  text,
});

const CANCELLED =
  "You cancelled this request, but members can still vote on it. " +
  "Look at the room and confirm to ask again, or wait for the vote.";
const CONFIRMABLE = ["summary", "confirm_again", "withdrawn"];

const hasVoters = (join) => (join.votes?.waitingOn.length ?? 0) > 0;

// `--rooms create-unsure`: the daemon didn't answer in time.
const UNSURE = {
  status: 502,
  body: {
    error: "the rooms daemon took too long; it may still finish. Check before you try again.",
    code: "daemon_timeout",
  },
};

// One DM per person.
const DM_IDS = new Map([
  [PEOPLE.sam.key, hex("d111")],
  [PEOPLE.priya.key, hex("d222")],
]);

const CHANGED_MEANWHILE = {
  status: 409,
  body: { error: "The room changed since you looked; review it again.", code: "changed_meanwhile" },
};

function startJoin(ctx, room, name, about) {
  const old = ctx.state.joins.find((j) => j.room === room);
  // A cancelled request still up for a vote is not revived by pairing again (Amendment 9).
  if (old?.stage === "withdrawn" && hasVoters(old))
    return { status: 409, body: { error: CANCELLED, code: "refused" } };
  const join = joinState(room, name, "summary", "Check the room before you join.");
  ctx.state.joins = [...ctx.state.joins.filter((j) => j !== old), { ...join, about }];
  ctx.changed(null, ["list"]);
  return { join };
}

export const JOIN_WRITES = {
  create(ctx, body) {
    if (ctx.state.scenario === "create-unsure") return UNSURE;
    if (body.email) ctx.state.settings.email = { address: body.email, consentedAt: at("19:10:00") };
    const room = ctx.state.newId();
    ctx.addRoom(room, String(body.name ?? "New room"), body.mode);
    ctx.changed(null, ["list"]);
    const folder = `C:\\Users\\me\\Signal Rooms\\${body.name}`;
    const held = { code: "ABCD-EFGH-JKLM-NPQR-STUV-WXYZ", key: ctx.state.newId() };
    ctx.state.rooms.at(-1).recovery = held;
    return { room, name: body.name, folder, recoveryCode: held.code, recoveryKey: held.key };
  },
  join(ctx) {
    const about = { mode: "full_trust", members: codeMembers() };
    return JOIN_REFUSALS[ctx.state.scenario] ?? startJoin(ctx, hex("be11"), "Project group", about);
  },
  "invites/accept"(ctx, body) {
    const invite = ctx.state.invites.find((i) => i.invite === body.invite);
    if (!invite)
      return { status: 409, body: { error: "That invite no longer works.", code: "no_invite" } };
    if (ctx.state.scenario === "unreachable") return JOIN_REFUSALS.unreachable;
    // The card stays until the request is signed or the invite is declined (Amendment 4).
    const inviter = { ...invite.inviter, role: "member" };
    const about = { mode: invite.mode, members: [PEOPLE.dana, inviter] };
    return startJoin(ctx, invite.room, invite.roomName, about);
  },
  "invites/decline"(ctx, body) {
    const gone = ctx.state.invites.find((i) => i.invite === body.invite);
    ctx.state.invites = ctx.state.invites.filter((i) => i !== gone);
    ctx.state.joins = ctx.state.joins.filter((j) => j.room !== gone?.room || j.stage !== "summary");
    ctx.changed(null, ["list"]);
    return {};
  },
  settings(ctx, body) {
    Object.assign(ctx.state.settings, body);
    return { settings: ctx.state.settings };
  },
  "relay-limits"(ctx, body) {
    for (const room of ctx.state.rooms) room.settings.relayLimits = body;
    return body;
  },
  "last-open"(ctx, body) {
    ctx.state.lastRoom = body.room ?? null;
    return {};
  },
  dm(ctx, body) {
    // Anyone in the picker (Amendment 53), yourself excepted.
    const them = Object.values(PEOPLE).find((who) => who !== PEOPLE.you && who.key === body.member);
    if (!them) return { status: 409, body: { error: "No such person.", code: "refused" } };
    const id = DM_IDS.get(them.key) ?? hex(`d${them.key.slice(0, 3)}`);
    const old = ctx.state.rooms.find((room) => room.id === id);
    if (old?.dm.blocked) {
      const error = "You blocked this person. Unblock them first.";
      return { status: 409, body: { error, code: "you_blocked" } };
    }
    // Their request is accepted by opening it; otherwise yours waits.
    const asked = ctx.state.dmRequests?.some((request) => request.person.key === them.key);
    if (asked) ctx.state.dmRequests = [];
    if (!old) {
      const dm = makeDm(id, them);
      ctx.state.rooms.push({ ...dm, dm: { ...dm.dm, state: asked ? "open" : "waiting" } });
    }
    ctx.changed(null, ["list"]);
    return { room: id, state: asked ? "open" : "waiting" };
  },
  "dm-block"(ctx, body) {
    for (const room of ctx.state.rooms) {
      if (room.dm && room.members.some((m) => m.key === body.member)) room.dm.blocked = body.on;
    }
    ctx.state.dmRequests = ctx.state.dmRequests?.filter((r) => r.person.key !== body.member);
    ctx.changed(null, ["list"]);
    return { blocked: body.on };
  },
};

/** The writes on a room you're still joining. */
export const PENDING_WRITES = {
  "join-confirm"(ctx, join, body) {
    // Only from these stages is anything written (Amendments 8 and 9).
    if (!CONFIRMABLE.includes(join.stage)) return CHANGED_MEANWHILE;
    if (ctx.state.scenario === "summary-changed" && !join.about?.hash) {
      const members = [...(join.about?.members ?? codeMembers()), person("c4c4", "Kim Park")];
      join.about = { ...join.about, members, hash: hex("5a5b") };
    }
    if (body.summary !== (join.about?.hash ?? SUMMARY_HASH)) return CHANGED_MEANWHILE;
    // The mode on the summary you confirmed is the most you're admitted at (Amendment 4).
    join.about = { mode: "full_trust", ...join.about };
    Object.assign(join, joinState(join.room, join.name, "requested", "Waiting for 1 vote."));
    ctx.state.invites = ctx.state.invites.filter((i) => i.room !== join.room);
    ctx.changed(null, ["list"]);
    if (body.email) ctx.state.settings.email = { address: body.email, consentedAt: at("19:10:00") };
    return { join: shown(join) };
  },
  "join-cancel"(ctx, join) {
    ctx.changed(null, ["list"]);
    // A request members can still vote on stays, as withdrawn (Amendment 11).
    if (hasVoters(join)) {
      Object.assign(join, { stage: "withdrawn", text: "Cancelled. Members can still vote." });
      return { outcome: "withdrawn" };
    }
    ctx.state.joins = ctx.state.joins.filter((j) => j !== join);
    return { outcome: join.stage === "joined" ? "left" : "forgotten" };
  },
};
