// What the reads show, built from the mock's one room state, so a list row, a head and a part
// can't disagree. Dev only.
import * as parts from "./parts.mjs";
import { canAct, me, standing } from "./roles.mjs";

const { at, PEOPLE } = parts;

const onlineCount = (room) => room.members.filter((m) => m.online).length;
const isDm = (room) => room.kind === "dm";

function listRow(room) {
  return {
    id: room.id,
    name: room.name,
    mode: room.mode,
    role: me(room).role,
    online: onlineCount(room),
    members: room.members.length,
    unread: room.unread,
    toVote: room.requests.filter((r) => r.youCanVote).length,
    sharesWaiting: room.shares.length,
    fullAuto: room.access.fullAuto,
    standing: standing(room),
    lastActivity: room.lastActivity,
    unchecked: [],
    ...(room.unchecked && {
      toVote: null,
      sharesWaiting: null,
      fullAuto: null,
      unchecked: ["toVote", "sharesWaiting", "fullAuto"],
    }),
  };
}

function dmRow(room) {
  const them = room.members.find((m) => !m.you);
  const { state, you, blocked, older } = room.dm;
  const isOpen = state === "open";
  const folder = isOpen && you && room.dm.them;
  return {
    id: room.id,
    person: them,
    state,
    online: isOpen ? them.online : null,
    lastSeen: isOpen ? them.lastSeen : null,
    unread: null,
    folder,
    you,
    them: room.dm.them,
    filesFolder: folder ? "C:\\Users\\me\\Signal Rooms\\Sam Reyes" : null,
    blocked,
    older,
  };
}

// What `settings-unchecked` couldn't read: no value, and each named (never off, never empty).
const UNREAD_SETTINGS = ["payer", "access", "optIn", "relay", "fileSharing"];
const unread = {
  ...Object.fromEntries(UNREAD_SETTINGS.map((name) => [name, null])),
  unchecked: UNREAD_SETTINGS,
};

// The rooms that could be checked; null rather than a 0 that skips one (Amendment 15).
function totalToVote(rows) {
  const sum = rows.reduce((total, row) => total + (row.toVote ?? 0), 0);
  return sum === 0 && rows.some((row) => row.toVote === null) ? null : sum;
}

/** GET /api/rooms. */
export function listing(state) {
  const rows = state.rooms.filter((room) => !isDm(room)).map(listRow);
  const dms = state.rooms.filter(isDm).map(dmRow);
  return {
    rooms: rows,
    dms,
    dmRequests: state.dmRequests ?? [],
    dmsBuilt: true,
    invites: state.invites,
    joining: state.joins
      .filter((join) => join.stage !== "joined")
      .map((join) => ({
        room: join.room,
        name: join.name,
        stage: join.stage,
        votesLeft: join.votes?.waitingOn.length ?? null,
        unchecked: [],
      })),
    lastRoom: state.lastRoom,
    toVote: totalToVote(rows),
    // Mentions are already counted inside chat and agent.
    unread: rows.reduce((sum, row) => sum + row.unread.chat + row.unread.agent, 0),
    unchecked: [],
  };
}

export function head(room) {
  return {
    id: room.id,
    name: room.name,
    kind: room.kind ?? "room",
    dm: isDm(room) ? dmRow(room) : null,
    mode: room.mode,
    yourMode: me(room).mode,
    you: { key: PEOPLE.you.key, role: me(room).role, canAct: canAct(room) },
    online: onlineCount(room),
    memberCount: room.members.length,
    // Cut off, the room's last sync is the one the standing names.
    lastSynced: room.standing.state === "no_link" ? room.standing.lastSynced : at("19:02:00"),
    syncing: false,
    fullAuto: room.access.fullAuto,
    standing: standing(room),
    requests: room.requests,
    suggestions: [],
    optInNeeded: room.mode !== me(room).mode,
    recoveryCodeWaiting: room.recovery !== null,
    sharesWaiting: room.shares.length,
    folder: room.folder,
    unchecked: [],
    ...(room.unchecked && {
      fullAuto: null,
      requests: null,
      sharesWaiting: null,
      unchecked: ["fullAuto", "requests", "sharesWaiting"],
    }),
  };
}

// Every member's report but your own.
const reports = (room) => room.members.filter((m) => !m.you).map((m) => parts.report(m));

/** The data of each `?parts=` name but `head`. */
export const PART_DATA = {
  members: (room) => ({
    members: room.members,
    pending: room.unchecked ? null : room.requests,
    kicked: room.kicked,
    unchecked: room.unchecked ? ["pending"] : [],
  }),
  codes: (room) => ({ codes: room.codes }),
  history: () => ({ rows: parts.history(), leftOut: 0 }),
  files: (room) => ({
    rows: room.files,
    lastSynced: at("18:58:00"),
    folder: room.folder,
    heldDeletes: room.held.length
      ? { count: room.held.length, sample: room.held.slice(0, 20) }
      : null,
    unchecked: room.filesUnchecked ?? [],
  }),
  agent: (room) => ({
    enabled: room.mode !== "chat_only",
    model: room.settings.model,
    payer: room.settings.payer,
    asks: room.asks,
    threadPct: room.threadPct,
    lastCompact: room.lastCompact,
    lastClear: room.lastClear,
    lastError: null,
    access: room.access,
  }),
  skills: (room) =>
    room.blind
      ? { ...room.skills, skills: [], unchecked: ["skills"] }
      : { ...room.skills, unchecked: [] },
  settings: (room) => {
    const reply = {
      ...room.settings,
      optIn: { ...room.settings.optIn },
      mode: room.mode,
      name: room.name,
      access: room.access,
      unchecked: [],
      ...(room.blind && unread),
    };
    // The first report has arrived by the next read.
    room.settings.optIn.collecting = false;
    return reply;
  },
  reports: (room) => ({ reports: reports(room), unchecked: [] }),
  code: (room) => ({
    repos: room.repos,
    work: room.work ?? null,
    warnings: room.warnings,
    sharedFiles: room.files.filter((file) => file.path.startsWith("shared/")),
    unchecked: [],
  }),
  shares: (room) => ({ shares: room.shares }),
};
