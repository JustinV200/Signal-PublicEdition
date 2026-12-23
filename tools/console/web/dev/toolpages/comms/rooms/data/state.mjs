// The rooms mock's whole state for one `--rooms <state>`, and the rooms added to it. The reads
// are built from it in views.mjs. Dev only.
import * as parts from "./parts.mjs";
import { me, MODE_RANK, updateMember } from "./roles.mjs";
import { applyState } from "./scenarios.mjs";

const { at, hex, ids, PEOPLE } = parts;

const request = () => ({
  id: ids.request,
  joiner: PEOPLE.priya,
  via: "code",
  at: null,
  codePublic: null,
  inviter: null,
  approved: [PEOPLE.dana],
  waitingOn: [PEOPLE.you, PEOPLE.sam],
  youCanVote: true,
  youCanOverride: true,
});

// Nobody's mode is above the room's; a member capped to it has nothing left to opt in to.
const within = (members, mode) =>
  members.map((m) =>
    MODE_RANK.indexOf(m.mode) > MODE_RANK.indexOf(mode)
      ? { ...m, mode, optedIn: true, optInText: null }
      : m,
  );

// What a chat only room has none of: its agent is off and nothing is shared.
const CHAT_ONLY = { agent: [], files: [], repos: [], warnings: [] };

export function makeRoom(id, name, extra = {}) {
  const room = {
    id,
    name,
    mode: "full_trust",
    standing: { state: "normal" },
    unread: { chat: 0, agent: 0, mentions: 0, events: 0 },
    folder: `C:\\Users\\me\\Signal Rooms\\${name}`,
    lastActivity: at("19:02:11"),
    members: parts.members(),
    requests: [],
    kicked: [],
    codes: [],
    chat: parts.chat(),
    agent: parts.agentThread(),
    asks: [],
    threadPct: 34,
    lastCompact: null,
    lastClear: null,
    files: parts.files(),
    skills: parts.skills(),
    access: parts.access(),
    settings: parts.settings(),
    repos: parts.repos(),
    warnings: parts.warnings(),
    shares: [],
    // `{code, key}` while a recovery code waits to be saved.
    recovery: null,
    // The paths whose deletes wait for you (Amendment 6).
    held: [],
    ...extra,
  };
  return { ...room, members: within(room.members, room.mode) };
}

/** The fresh state for `scenario`. */
export function makeState(scenario) {
  const state = {
    scenario,
    rooms: [
      makeRoom(ids.website, "Website project", {
        unread: { chat: 3, agent: 0, mentions: 0, events: 1 },
        requests: [request()],
        asks: parts.asks(),
      }),
      makeRoom(ids.ops, "Ops", {
        mode: "secure",
        // A plain member here.
        members: parts
          .members()
          .map((m) => (m.you ? { ...m, role: "member", grants: [], powers: [] } : m)),
        unread: { chat: 4, agent: 0, mentions: 1, events: 0 },
        lastActivity: at("18:39:02"),
      }),
    ],
    invites: [
      {
        invite: ids.invite,
        room: ids.bookClub,
        roomName: "Book club",
        mode: "chat_only",
        inviter: { ...PEOPLE.sam, role: null },
        expiresAt: "2026-12-22T15:00:00.000Z",
      },
    ],
    joins: [
      {
        room: ids.research,
        name: "Research",
        stage: "requested",
        ready: true,
        votes: { approved: [PEOPLE.dana], waitingOn: [PEOPLE.sam, PEOPLE.jo] },
        newMembers: [],
        deniedBy: null,
        text: "Waiting for 2 votes.",
      },
    ],
    lastRoom: ids.website,
    settings: {
      relays: { mode: "public", urls: [] },
      sendTyping: true,
      sendReceipts: true,
      email: { address: "ali@example.com", consentedAt: at("09:00:00") },
    },
    newId: (() => {
      let next = 1;
      return () => hex((0xf000 + next++).toString(16));
    })(),
  };
  applyState(state, scenario, { makeDm, makeRoom });
  for (const join of state.joins.filter((j) => j.stage === "joined")) addJoined(state, join);
  return state;
}

/**
 * A join that ended `joined` is a room. You're in at the mode you confirmed and no higher
 * (Amendment 4); a join that never went through `join-confirm` confirmed none, so it's a
 * mode below, waiting on your opt-in.
 */
export function addJoined(state, join) {
  const mode = join.about?.mode;
  const blank = mode === "chat_only" ? CHAT_ONLY : {};
  const room = makeRoom(join.room, join.name, mode ? { ...blank, mode } : {});
  const you = me(room);
  const standingIn = mode
    ? { mode, optedIn: true, optInText: null }
    : { mode: "secure", optedIn: false, optInText: `${you.name}: hasn't opted in` };
  updateMember(room, you.key, { role: "member", grants: [], powers: [], ...standingIn });
  state.rooms.push(room);
}

/** A DM with `them`: a two-person chat. */
export function makeDm(id, them) {
  const [other, you] = parts.members();
  const room = makeRoom(id, them.name, {
    ...CHAT_ONLY,
    kind: "dm",
    mode: "chat_only",
    chat: parts.dmChat(them),
  });
  const members = [
    { ...you, role: "member", grants: [], powers: [], mode: "chat_only" },
    { ...other, ...them, ...parts.presence(them), role: "member", you: false, mode: "chat_only" },
  ];
  const dm = { state: "open", you: false, them: false, blocked: false, older: [] };
  return { ...room, name: "Direct message", members, dm };
}
