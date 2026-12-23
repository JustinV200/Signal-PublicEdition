// The rooms contract's part 10 examples, with full 64-hex ids, as the console sends them.
export const hex = (seed: string): string => seed.repeat(16);

export const sam = {
  key: hex("5b0d"),
  keyShort: "5B0D E4A8",
  keyFull: "5B0D-E4A8",
  name: "Sam Reyes",
  role: null,
  label: "known",
  labelText: "known: you share Ops",
};

export const listing = {
  rooms: [
    {
      id: hex("7f3a"),
      name: "Website project",
      mode: "full_trust",
      role: "manager",
      online: 3,
      members: 4,
      unread: { chat: 3, agent: 0, mentions: 0, events: 1 },
      toVote: 1,
      sharesWaiting: 0,
      fullAuto: false,
      standing: { state: "normal" },
      lastActivity: "2026-12-21T19:02:11.000Z",
      unchecked: [],
    },
    {
      id: hex("91c2"),
      name: "Ops",
      mode: "secure",
      role: "member",
      online: 1,
      members: 3,
      unread: { chat: 4, agent: 0, mentions: 1, events: 0 },
      toVote: 0,
      sharesWaiting: 0,
      fullAuto: false,
      standing: { state: "no_link", lastSynced: "2026-12-21T18:40:00.000Z" },
      lastActivity: "2026-12-21T18:39:02.000Z",
      unchecked: [],
    },
  ],
  dms: [],
  dmRequests: [],
  dmsBuilt: true,
  invites: [
    {
      invite: hex("ab12"),
      room: hex("c0de"),
      roomName: "Book club",
      mode: "chat_only",
      inviter: sam,
      expiresAt: "2026-12-22T15:00:00.000Z",
    },
  ],
  joining: [
    { room: hex("d00d"), name: "Research", stage: "requested", votesLeft: 2, unchecked: [] },
  ],
  lastRoom: hex("7f3a"),
  toVote: 1,
  unread: 7,
  unchecked: [],
};

export const detail = {
  head: {
    id: hex("7f3a"),
    name: "Website project",
    kind: "room",
    dm: null,
    mode: "full_trust",
    yourMode: "secure",
    you: {
      key: hex("aa01"),
      role: "manager",
      canAct: {
        invite: true,
        kickMembers: true,
        kickManagers: false,
        promoteDemote: false,
        grants: true,
        powers: false,
        settings: true,
        mode: false,
        end: false,
        transfer: false,
        clear: true,
      },
    },
    online: 3,
    memberCount: 4,
    lastSynced: "2026-12-21T19:02:00.000Z",
    syncing: false,
    fullAuto: false,
    standing: { state: "below_mode", yourMode: "secure" },
    requests: [
      {
        id: hex("e1e1"),
        joiner: { ...sam, key: hex("9f9f"), role: "member", label: "new" },
        via: "code",
        at: null,
        codePublic: null,
        inviter: null,
        approved: [],
        waitingOn: [],
        youCanVote: true,
        youCanOverride: true,
      },
    ],
    suggestions: [],
    optInNeeded: true,
    recoveryCodeWaiting: false,
    sharesWaiting: 0,
    folder: "C:\\Users\\me\\Signal Rooms\\Website project",
    unchecked: [],
  },
  members: {
    ok: true,
    data: {
      members: [
        {
          ...sam,
          role: "member",
          label: null,
          labelText: "",
          you: false,
          online: true,
          lastSeen: "2026-12-21T19:02:09.000Z",
          grants: ["invite"],
          powers: [],
          mode: "read_only_agent",
          optedIn: false,
          optInText: "Sam Reyes: still Read-only agent (hasn't opted in)",
        },
      ],
      pending: [],
      kicked: [],
      unchecked: [],
    },
  },
};

const who = { key: sam.key, name: sam.name, keyShort: sam.keyShort, keyFull: sam.keyFull };
const ask = {
  hash: hex("00a1"),
  author: hex("5b0d"),
  authorName: "Sam Reyes",
  keyShort: sam.keyShort,
  keyFull: sam.keyFull,
  placedAt: null,
  mine: false,
  at: "2026-12-21T19:05:00.000Z",
  kind: "ask",
  text: "Which test fails?",
  mentionsMe: false,
  ask: null,
  asker: null,
  runner: who,
  questions: null,
  question: null,
  answers: null,
};

export const thread = {
  messages: [
    ask,
    { ...ask, hash: hex("00a2"), kind: "reply", text: "`test_session` fails.", ask: ask.hash },
  ],
  next: "1766343900.5b0d.12",
  skipped: 0,
  seen: [
    {
      hash: hex("00a2"),
      readers: [{ key: hex("aa01"), name: "Ali Khan", keyShort: "", keyFull: "" }],
    },
  ],
  unchecked: [],
};
