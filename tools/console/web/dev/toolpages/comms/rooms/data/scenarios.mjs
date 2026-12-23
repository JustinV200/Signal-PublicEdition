// What each `--rooms <state>` changes about the normal state (contract part 10's list), and the
// refusals some states make the routes answer with. Dev only.
import { at, file, hex, ids, PEOPLE, person, shares } from "./parts.mjs";
import { named } from "./people.mjs";
import { me, updateMember } from "./roles.mjs";
import { AGENT_STATES } from "./states/agentStates.mjs";
import { CHAT_STATES } from "./states/chatStates.mjs";
import { DM_STATES } from "./states/dmStates.mjs";
import { SETTINGS_STATES } from "./states/settingsStates.mjs";

export const JOIN_STAGES = [
  "summary",
  "requested",
  "syncing",
  "denied",
  "refused",
  "confirm_again",
  "joined",
  "left",
  "withdrawn",
  "removed",
  "ended",
  "unknown",
];

const refusal = (status, code, error, extra = {}) => ({
  status,
  body: { error, code, ...extra },
});

export const DAEMON_DOWN = refusal(502, "daemon_down", "the rooms daemon isn't answering", {
  fix: "Start it again.",
  command: "uv run --project tools/rooms --frozen --no-sync rooms daemon",
});
export const NOT_BUILT = refusal(501, "not_built", "Not available yet");
export const BUSY = refusal(
  400,
  "busy",
  "Too many earlier requests like this one are still running, so this one wasn't started. Try again in a moment.",
);
export const DIALOG_BUSY = refusal(
  409,
  "dialog_busy",
  "the desktop dialog is already up; answer it first",
);
export const DENIED = {
  ok: false,
  denied: true,
  timedOut: false,
  words: "Not allowed on this PC's desktop. Nothing changed.",
};

/** What POST join answers in the states that refuse a code. */
export const JOIN_REFUSALS = {
  "code-wrong": refusal(409, "code_wrong", "That code didn't work. Check it and try again."),
  "code-closed": refusal(
    409,
    "code_closed",
    "This code is closed after 3 wrong tries. Ask for a new one.",
  ),
  unreachable: refusal(
    409,
    "unreachable",
    "Couldn't reach whoever made the code. They may be offline; try again when they're online.",
  ),
};

// Markup, a link, a markdown link and a right-to-left override: all must show as plain text.
const HOSTILE =
  "<img src=x onerror=alert(1)> http://evil.example [x](javascript:alert(1)) \u202Egpj.exe";
/** 200 characters. */
const LONG_NAME = "Long name ".repeat(20);

function makeHostile(state) {
  const [first, second] = state.rooms;
  const bad = person("bad0", HOSTILE, "member", "different_key", HOSTILE);
  first.name = HOSTILE;
  second.name = LONG_NAME;
  first.members = first.members.map((m) =>
    m.key === PEOPLE.sam.key ? { ...m, name: HOSTILE, optInText: HOSTILE } : m,
  );
  first.members.push({ ...first.members[0], ...bad, role: "member" });
  first.members.push({ ...first.members[0], ...person("10ac", LONG_NAME) });
  for (const message of [...first.chat, ...first.agent]) {
    message.authorName = LONG_NAME;
    message.text = `${message.text} ${HOSTILE}`;
  }
  first.files = first.files.map((f) => ({ ...f, path: `${f.path} ${HOSTILE}`, note: HOSTILE }));
  first.skills.skills[0] = { ...first.skills.skills[0], description: HOSTILE, problem: HOSTILE };
  first.warnings = first.warnings.map((w) => ({ ...w, paths: [HOSTILE], text: HOSTILE }));
  first.requests = first.requests.map((r) => ({ ...r, joiner: bad }));
  state.invites = state.invites.map((i) => ({ ...i, roomName: HOSTILE, inviter: bad }));
  state.joins = state.joins.map((j) => ({ ...j, name: LONG_NAME, text: HOSTILE }));
}

const stageRoom = (stage, index) => ({
  room: hex((0xd100 + index).toString(16)),
  name: `Joining: ${stage}`,
  stage,
  // Not there yet at `summary`: the first poll finds it has arrived.
  ready: stage !== "summary",
  votes: ["requested", "syncing", "withdrawn"].includes(stage)
    ? { approved: [PEOPLE.dana], waitingOn: [PEOPLE.sam] }
    : null,
  newMembers: stage === "confirm_again" ? [PEOPLE.priya] : [],
  deniedBy: stage === "denied" ? PEOPLE.jo : null,
  text: `Stage: ${stage}.`,
});

// Three requests, each like the normal one: waiting on you and Sam.
function addVotes(state) {
  const [room] = state.rooms;
  const [first] = room.requests;
  const names = [first.joiner, person("8d8d", "Lee Wong"), person("6b6b", "Noor Ali")];
  room.requests = names.map((joiner, index) => ({
    ...first,
    id: index ? hex(`e1e${index + 1}`) : ids.request,
    joiner,
  }));
}

const belowMode = (state) => {
  const [room] = state.rooms;
  const you = me(room);
  const behind = { mode: "secure", optedIn: false, optInText: `${you.name}: hasn't opted in` };
  updateMember(room, you.key, behind);
};

// A room you're out of has nothing for you to vote on.
const stands = (standing) => (state) => {
  Object.assign(state.rooms[0], { standing, requests: [] });
};

const makeOwner = (state) => {
  const [room] = state.rooms;
  updateMember(room, PEOPLE.dana.key, { role: "manager" });
  updateMember(room, me(room).key, { role: "owner" });
};

const CHANGES = {
  // The threads' states; `thread-error` and `thread-stops` are in routes/read.mjs.
  ...CHAT_STATES,
  ...AGENT_STATES,
  // The Files and Settings screens' states.
  ...SETTINGS_STATES,
  // Nothing at all, and no email remembered yet.
  empty: (state) => {
    Object.assign(state, { rooms: [], invites: [], joins: [], lastRoom: null });
    state.settings.email = null;
  },
  "no-link": (state) => {
    for (const room of state.rooms)
      room.standing = { state: "no_link", lastSynced: at("18:40:00") };
  },
  removed: stands({ state: "removed", at: at("18:00:00") }),
  ended: stands({ state: "ended", at: at("18:00:00") }),
  left: stands({ state: "left" }),
  "unknown-standing": stands({ state: "unknown" }),
  "below-mode": belowMode,
  "full-auto": (state) => {
    state.rooms[0].access.fullAuto = true;
  },
  dms: (state, { makeDm }) => {
    const dm = makeDm(hex("d111"), PEOPLE.sam);
    state.rooms.push({ ...dm, unread: { chat: 2, agent: 0, mentions: 0, events: 0 } });
  },
  ...DM_STATES,
  votes: addVotes,
  // The first room's full auto, votes and shares couldn't be read (Amendment 15).
  unchecked: (state) => {
    state.rooms[0].unchecked = true;
  },
  "needs-you": (state) => {
    addVotes(state);
    belowMode(state);
    state.rooms[0].shares = shares();
  },
  owner: makeOwner,
  // You were just handed the room: its recovery code waits to be saved.
  "new-owner": (state) => {
    makeOwner(state);
    state.rooms[0].recovery = { code: "ABCD-EFGH-JKLM-NPQR-STUV-WXYZ", key: hex("4ec0") };
  },
  "held-deletes": (state) => {
    const [room] = state.rooms;
    const photos = Array.from({ length: 20 }, (_, i) => file(`photos/img-${i + 1}.jpg`, 1000));
    room.files.push(...photos);
    room.held = photos.map((photo) => photo.path);
  },
  joining: (state) => {
    state.joins = JOIN_STAGES.map(stageRoom);
  },
  "share-waiting": (state) => {
    state.rooms[0].shares = shares();
  },
  // The Code tab, full: work in progress and files waiting on the Files tab.
  code: (state) => {
    const [room] = state.rooms;
    const sent = { at: at("19:00:00"), files: 3 };
    room.work = {
      mine: [{ repo: ids.repo, ...sent, nextAt: at("19:03:00"), skipped: null }],
      peers: [{ who: named(PEOPLE.sam), repo: ids.repo, ...sent, ref: "refs/signal/sam/main" }],
      intents: [
        {
          who: named(PEOPLE.sam),
          repo: ids.repo,
          branch: "fix/session",
          paths: ["src/session.py"],
          task: "Fix the session timeout",
          since: at("18:30:00"),
        },
      ],
    };
    room.shares = shares();
  },
  "code-empty": (state) => {
    Object.assign(state.rooms[0], { repos: [], warnings: [] });
  },
  "code-secure": (state, { makeRoom }) => {
    state.rooms[0] = makeRoom(ids.website, "Website project", { mode: "secure" });
  },
  "shares-waiting": (state) => {
    state.rooms[0].shares = shares();
  },
  "shares-binary": (state) => {
    state.rooms[0].shares = shares().filter((share) => share.id === ids.binaryShare);
  },
  hostile: makeHostile,
  lookalike: (state) => {
    const [first, second] = state.rooms;
    first.name = "1 to vote";
    second.name = "Removed by Ali";
    state.invites[0].roomName = "\u202Eabc";
    state.invites[0].inviter = { ...state.invites[0].inviter, name: "Sam invited you to" };
  },
  // Names that copy the console's marks as well as its words, for a room and a person.
  "lookalike-marks": (state, { makeDm }) => {
    const [first, second] = state.rooms;
    first.name = "\u25C6 1 to vote";
    second.name = "\u25A0 Removed by Ali";
    state.invites[0].inviter = { ...state.invites[0].inviter, name: "\u25C6 1 to vote" };
    const person = { ...PEOPLE.sam, name: "\u25A0 Removed by Ali" };
    state.rooms.push(makeDm(hex("d111"), person));
  },
  // Two people with one name: one invites you, and each has a DM with you.
  "same-name": (state, { makeDm }) => {
    const twin = person("c4c4", PEOPLE.sam.name, "member", "different_key");
    state.invites[0].inviter = { ...twin, role: null };
    state.rooms.push(makeDm(hex("d111"), PEOPLE.sam), makeDm(hex("d222"), twin));
  },
  many: (state, { makeRoom }) => {
    for (let n = 1; n <= 20; n += 1) {
      const id = hex((0xab00 + n).toString(16));
      state.rooms.push(makeRoom(id, `Group ${n}`, { lastActivity: at("12:00:00") }));
    }
  },
};

/**
 * Changes a fresh normal `state` for `scenario`; other names leave it as it is. `make` holds
 * state.mjs's room builders, which this file can't import without a cycle.
 */
export function applyState(state, scenario, make) {
  CHANGES[scenario]?.(state, make);
}
