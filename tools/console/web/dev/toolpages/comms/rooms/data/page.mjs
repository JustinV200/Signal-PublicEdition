// GET /api/tools/rooms/page and its sibling routes, as the other comms tools' mock serves them,
// and the other reads that don't name a room's parts. Dev only.
import { listing } from "./views.mjs";
import { hex, named, PEOPLE, presence } from "./parts.mjs";
import { DAEMON_DOWN } from "./scenarios.mjs";

const ok = (data) => ({ ok: true, data });

const statusData = (isDown = false) =>
  ok({
    row: {
      id: "rooms",
      name: "Rooms",
      platform: "Windows",
      supported_here: true,
      setup_status: "done",
      state: isDown ? "down" : "active",
      words: isDown ? DAEMON_DOWN.body.error : "installed",
      fix: null,
      command: null,
      wired: true,
    },
    checked_at: new Date().toISOString(),
    mcp: ["rooms"],
    hooks: [],
    autostart: null,
    autostart_error: null,
    state_folder: "tools/rooms/.state",
  });

// `unchecked`: neither who's online nor the folder could be read (Amendment 17).
const advancedData = (isUnchecked) => ({
  keyFull: PEOPLE.you.keyFull,
  nodeId: hex("40de"),
  roomsFolder: isUnchecked ? null : "C:\\Users\\me\\Signal Rooms",
  links: isUnchecked
    ? []
    : [
        { name: "Sam Reyes", path: "direct", relay: null, rttMs: 18 },
        { name: "Jo Park", path: "relay", relay: "use1-1.relay.iroh.network", rttMs: 74 },
      ],
  unchecked: isUnchecked ? ["links", "roomsFolder"] : [],
});

const downPart = () => {
  const { error, fix, command } = DAEMON_DOWN.body;
  return { ok: false, error, fix, command };
};

const failedPart = () => ({
  ok: false,
  error: "the tool didn't answer",
  fix: "Check again when it has.",
});

/**
 * The provider page's asked parts; with the daemon down, what comes from it fails.
 * `pageState` is `--page-state`, as the other comms tools read it; `reads` counts view reads.
 */
export function toolPage(state, query, { pageState, reads }) {
  const isDown = state.scenario === "daemon-down";
  const view = () => {
    // `daemon-stops`: the first read is good, then the daemon goes.
    if (isDown || (state.scenario === "daemon-stops" && reads > 1)) return downPart();
    if (pageState === "error" || (pageState === "stale" && reads > 1)) return failedPart();
    const list = listing(state);
    const empty = { rooms: [], dms: [], dmRequests: [], invites: [], joining: [] };
    const none = { ...empty, toVote: 0, unread: 0 };
    return ok(pageState === "empty" ? { ...list, ...none, lastRoom: null } : list);
  };
  const readers = {
    status: () => statusData(isDown),
    settings: () => ok([]),
    activity: () => ok({ rows: [], more: false }),
    view,
    advanced: () => (isDown ? downPart() : ok(advancedData(state.scenario === "unchecked"))),
  };
  const asked = (query.get("parts") ?? Object.keys(readers).join(",")).split(",");
  return {
    tool: "rooms",
    ...Object.fromEntries(asked.filter((p) => p in readers).map((p) => [p, readers[p]()])),
  };
}

export const checkReply = (state) => statusData(state.scenario === "daemon-down");

const has = (room, who) => room.members.some((m) => m.key === who.key);

/** The people you know, with the rooms you share. */
export const people = (state) => ({
  people: [PEOPLE.sam, PEOPLE.priya].map((who) => ({
    ...who,
    ...presence(who),
    rooms: state.rooms
      .filter((room) => room.kind !== "dm" && has(room, who))
      .map((room) => ({ id: room.id, name: room.name })),
  })),
});

export const tools = () => ({
  builtin: ["Read", "Grep", "Shell"],
  servers: ["mail", "calendar"],
});

const reviewFile = (path, text, extra = {}) => ({
  path,
  size: text?.length ?? 0,
  sha256: hex("fa11"),
  binary: false,
  text,
  ...extra,
});

export function skillReview(room, name) {
  const skill = room.skills.skills.find((s) => s.name === name);
  const files = [reviewFile("SKILL.md", `# ${name}\n`)];
  const isIncomplete = name === "unshowable";
  if (isIncomplete) {
    const note = "This file can't be shown in full.";
    files.push(reviewFile("", null, { sha256: "", binary: true, note }));
  }
  // A state that needs a long or binary skill lists the other files on the room.
  for (const [path, text, extra] of room.skillFiles ?? []) {
    files.push(reviewFile(path, text, extra));
  }
  return {
    name,
    source: `room ${room.name}`,
    digest: isIncomplete ? "" : (skill?.digest ?? hex("5c00")),
    fileCount: files.length,
    totalBytes: files.reduce((sum, file) => sum + file.size, 0),
    files,
    diff: null,
  };
}

export const preview = (room, op) => ({
  op,
  allowed: true,
  reason: null,
  needsDialog: ["kick", "promote", "demote", "transfer", "end", "mode_change"].includes(op),
  title: `${op.replace("_", " ")}?`,
  fingerprint: ["kick", "promote", "demote", "transfer"].includes(op) ? PEOPLE.sam.keyFull : null,
  lines: [`Room: ${room.name}`, `Asked by: ${named(PEOPLE.you).name}`],
  voids: [],
});
