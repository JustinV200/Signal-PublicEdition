// The rooms mock's ids (contract part 10, full 64-hex), and one room's parts as it keeps them:
// members, files, skills, agent, settings and code. People are in people.mjs and the two threads
// in threads.mjs; both are re-exported here. Dev only.
import { at, hex, named, person, PEOPLE } from "./people.mjs";

export { at, hex, named, person, PEOPLE };
export { agentThread, asks, chat, dmChat, message } from "./threads.mjs";

export const ids = {
  website: hex("7f3a"),
  ops: hex("91c2"),
  bookClub: hex("c0de"),
  research: hex("d00d"),
  invite: hex("ab12"),
  request: hex("e1e1"),
  repo: "0123456789abcdef",
  textShare: "a".repeat(32),
  binaryShare: "b".repeat(32),
  hiddenShare: "c".repeat(32),
};

const member = (who, extra = {}) => ({
  ...who,
  you: who === PEOPLE.you,
  online: true,
  lastSeen: at("19:02:09"),
  grants: [],
  powers: [],
  mode: "full_trust",
  optedIn: true,
  optInText: null,
  ...extra,
});

/** Whether someone you know from outside this room is online: Sam is, Priya isn't. */
export const presence = (who) => ({ online: who.key === PEOPLE.sam.key, lastSeen: null });

export const members = () => [
  member(PEOPLE.dana, { role: "owner" }),
  member(PEOPLE.you, { grants: ["settings"], powers: ["invite", "clear"] }),
  member(PEOPLE.sam, {
    grants: ["invite"],
    mode: "read_only_agent",
    optedIn: false,
    optInText: "Sam Reyes: still Read-only agent (hasn't opted in)",
  }),
  member(PEOPLE.jo, { online: false, lastSeen: at("14:10:00") }),
];

export const file = (path, size, extra = {}) => ({
  path,
  size,
  author: named(PEOPLE.sam),
  agent: null,
  version: "3",
  state: "synced",
  done: null,
  syncedAt: at("18:58:00"),
  executable: false,
  conflict: false,
  note: null,
  ...extra,
});

export const files = () => [
  file("notes/plan.md", 4120),
  file("data/results.csv", 2_400_000, { state: "syncing", done: 900_000, syncedAt: null }),
  file("scripts/run.ps1", 610, { executable: true }),
  file("shared/api.ts", 1800, { agent: "Mgr: CI", conflict: true, note: "two versions" }),
];

export const skills = () => ({
  available: true,
  reason: null,
  autoApprove: false,
  skills: [
    ["weekly-report", "approved", "Formats a weekly report."],
    ["triage", "changed", "Sorts new issues."],
    ["release", "not_approved", "Cuts a release."],
    // Its review is incomplete (Amendment 8).
    ["unshowable", "not_approved", "Has a file whose name can't be shown."],
  ].map(([name, state, description], index) => ({
    name,
    state,
    description,
    digest: hex(`5c0${index}`),
    fileCount: 2,
    totalBytes: 3100,
    problem: null,
  })),
});

export const access = () => ({
  toolPicks: ["Read"],
  fullAuto: false,
  contribute: null,
  contributing: null,
});

export const settings = () => ({
  model: "sonnet",
  payer: { runsOn: "asker", member: null, include: [], exclude: [] },
  optIn: {
    ticked: ["information"],
    files: [],
    information: "Laptop, weekday evenings",
    scripts: [],
    tooBig: false,
    // True until the settings part has been read once (data/views.mjs).
    collecting: true,
  },
  email: "ali@example.com",
  relay: {
    on: false,
    running: false,
    url: null,
    clients: 0,
    reached: false,
    error: null,
    usage: null,
  },
  relayLimits: { bytesPerSec: 2_000_000, monthlyBytes: 50_000_000_000, newConnsPerMin: 60 },
  fileSharing: "ask",
});

export const repos = () => [
  {
    id: ids.repo,
    name: "website",
    path: "C:\\code\\website",
    remote: "github.com/example/website",
    alsoLinkedBy: null,
    shared: true,
    rules: { branches: null, folders: null, exclude: ["data/"], builtinExclude: [".env"] },
  },
];

export const warnings = () => [
  {
    kind: "overlap",
    repo: ids.repo,
    branch: "main",
    who: named(PEOPLE.sam),
    paths: ["src/session.py"],
    text: "You and Sam Reyes both changed src/session.py.",
  },
];

/** The report `member` sent. */
export const report = (member) => {
  const { key, keyShort, keyFull, name, role, label, labelText } = member;
  return {
    person: { key, keyShort, keyFull, name, role, label, labelText },
    at: at("12:00:00"),
    tools: [{ id: "sessions", name: "Sessions", shared: true }],
    computer: {
      os: "Windows 11",
      cpu: "Ryzen 7",
      cores: 8,
      ramGb: 32,
      gpus: [{ name: "RTX 4070", vramGb: 12 }],
      diskGb: 1000,
      diskFreeGb: 420,
    },
    claude: { plan: "Max", fiveHourLeftPct: 60, weeklyLeftPct: 45 },
    skills: ["ponytail"],
    mcpServers: ["mail"],
  };
};

const share = (id, name, why, size) => ({
  id,
  name,
  source: "agent worktree",
  repo: ids.repo,
  branch: "fix/session",
  agent: "Mgr: CI",
  size,
  why,
  askedAt: at("19:01:00"),
});

export const shares = () => [
  share(ids.textShare, "notes.txt", "setting", 42),
  share(ids.binaryShare, "model.bin", "large", 600_000),
  // Holds a zero-width space, so it is offered as a file, never as text (Amendment 5).
  share(ids.hiddenShare, "hidden.txt", "setting", 13),
];

export const history = () => [
  {
    id: hex("1111"),
    at: at("10:00:00"),
    by: PEOPLE.dana,
    op: "grant",
    words: "Dana Ng changed a member's grants",
    dropped: null,
  },
  {
    id: hex("1112"),
    at: at("10:05:00"),
    by: PEOPLE.sam,
    op: "kick",
    words: "Sam Reyes removed a member",
    dropped: "Sam Reyes can't remove members.",
  },
];
