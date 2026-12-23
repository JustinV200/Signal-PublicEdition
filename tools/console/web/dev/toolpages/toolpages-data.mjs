// Canned data for the tool pages' mock routes (mock-toolpages.mjs): each tool's
// status row, settings rows, view and advanced JSON, and the activity log's seed,
// shaped as the console server's /api/tools/<tool>/page parts. Mirrors
// console/server/tool_pages (the contract in the m2-u06 plan, section 2).
export { chamberRuns, chamberSettings, runStatus } from "./chamber-data.mjs";
import { HARDWARE_HEALTH_WORDS, HARDWARE_NAMES, HARDWARE_REGISTRY } from "./hardware-data.mjs";
const MS_PER_MINUTE = 60_000;
const MS_PER_HOUR = 60 * MS_PER_MINUTE;
const MS_PER_DAY = 24 * MS_PER_HOUR;

/** The tools with a page, by id. */
export const TOOL_NAMES = {
  sessions: "Background Claude sessions",
  usage: "Usage tracker",
  "analysis-chamber": "Analysis chamber",
  ...HARDWARE_NAMES,
};

const REGISTRY = {
  sessions: {
    mcp: ["sessions"],
    hooks: [],
    platform: "Windows + Linux (untested)",
    stateFolder: "tools/sessions/.state",
    log: "tools/sessions/.state/daemon.log",
    task: "Signal sessions daemon",
  },
  usage: {
    mcp: [],
    hooks: ["SubagentStart", "SubagentStop"],
    platform: "Windows + Linux (untested)",
    stateFolder: "tools/usage/.state",
    log: "tools/usage/.state/errors.log",
    task: null,
  },
  "analysis-chamber": {
    mcp: ["analysis-chamber"],
    hooks: [],
    platform: "Windows + Linux (untested)",
    stateFolder: "tools/analysis-chamber/.state",
    log: null,
    task: "Signal analysis-chamber daemon",
  },
  ...HARDWARE_REGISTRY,
};

const HEALTH_WORDS = {
  sessions: "3 repos found; daemon running",
  usage: "state file updated 2m ago",
  "analysis-chamber": "installed, daemon running",
  ...HARDWARE_HEALTH_WORDS,
};

const iso = (ms) => new Date(ms).toISOString();

/** A tool's `setup status --json` row for the `--page-health` flag. */
export function statusRow(tool, health) {
  const base = {
    id: tool,
    name: TOOL_NAMES[tool],
    platform: REGISTRY[tool].platform,
    supported_here: true,
    setup_status: "done",
    state: "active",
    words: HEALTH_WORDS[tool],
    fix: null,
    command: null,
    wired: true,
    detected: false,
    venv_hint: null,
    active: true,
  };
  if (health === "down") {
    return {
      ...base,
      state: "down",
      words: "installed, daemon not running",
      fix: "Start the daemon, then check again.",
      command: `uv run --project tools/${tool} ${tool} serve`,
    };
  }
  if (health === "not-wired") return { ...base, wired: false };
  if (health === "off") return { ...base, active: false };
  if (health === "not-set-up") {
    return { ...base, state: "not_set_up", setup_status: "", words: "not set up", wired: false };
  }
  return base;
}

/** A logon daemon's `setup autostart` row, as the server trims it (named by the task). */
const daemonTask = (name) => ({
  name,
  state: "on",
  running: true,
  next_run: null,
  last_run: iso(Date.now() - 3 * MS_PER_HOUR),
  last_result: "ok",
  when: { kind: "logon" },
});

/** A tool's `status` part data. */
export function statusData(tool, health, checkedAt) {
  const facts = REGISTRY[tool];
  return {
    row: statusRow(tool, health),
    checked_at: iso(checkedAt),
    mcp: facts.mcp,
    hooks: facts.hooks,
    autostart: facts.task ? daemonTask(facts.task) : null,
    autostart_error: null,
    state_folder: facts.stateFolder,
    log: facts.log ?? null,
  };
}

const LOADED_AT = Date.now();
/** One usage reading for the header (mock-pages.mjs) and the Usage page, so they agree. */
export const USAGE_READING = {
  fiveHour: {
    usedPct: 42,
    resetsAt: iso(LOADED_AT + 130 * MS_PER_MINUTE),
    changedAt: iso(LOADED_AT - 9 * MS_PER_MINUTE),
    seenAt: iso(LOADED_AT - 2 * MS_PER_MINUTE),
    source: "claude /usage",
  },
  sevenDay: {
    usedPct: 18,
    resetsAt: iso(LOADED_AT + 2 * MS_PER_DAY + 19 * MS_PER_HOUR),
    changedAt: iso(LOADED_AT - 12 * MS_PER_MINUTE),
    seenAt: iso(LOADED_AT - 2 * MS_PER_MINUTE),
    source: "claude /usage",
  },
  fableWeek: {
    usedPct: 8,
    resetsAt: iso(LOADED_AT + 2 * MS_PER_DAY + 19 * MS_PER_HOUR),
    changedAt: iso(LOADED_AT - 40 * MS_PER_MINUTE),
    seenAt: iso(LOADED_AT - 2 * MS_PER_MINUTE),
    source: "claude /usage",
  },
  agents: 5,
  sessions: 2,
  updatedAt: iso(LOADED_AT - 2 * MS_PER_MINUTE),
};

/** The guard JSON (`usage check`, trimmed): `go`, `pause` (no fresh reading, poll failed) or `down`. */
function usageGuard(kind) {
  if (kind === "down") return null;
  const isPause = kind === "pause";
  return {
    verdict: isPause ? "pause" : "go",
    reason: isPause
      ? "No fresh usage reading: the newest is from Mon 14 Dec 09:12 (31 h ago), from the status line."
      : "",
    cost_today_usd: 12.34,
    guard: { pause_when_unknown: true, daily_cost_usd: 150, settings_problem: null },
    cli_poll: {
      polled_at: iso(LOADED_AT - 2 * MS_PER_MINUTE),
      error: isPause ? "claude exited with code 1" : null,
      error_at: isPause ? iso(LOADED_AT - 2 * MS_PER_MINUTE) : null,
      note: isPause
        ? "The last /usage poll failed at 14:01: claude exited with code 1; showing the older reading."
        : null,
    },
  };
}

/** The usage view JSON. */
export function usageView({ isMissing, isWeeklyMissing = false, guard = "go" }) {
  if (isMissing) {
    return {
      has_file: false,
      five_hour: null,
      seven_day: null,
      agents: 0,
      sessions: 0,
      updated_at: null,
    };
  }
  const { fiveHour, sevenDay } = USAGE_READING;
  const window = (w) => ({
    used_pct: w.usedPct,
    resets_at: w.resetsAt,
    changed_at: w.changedAt,
    seen_at: w.seenAt,
    source: w.source,
  });
  return {
    has_file: true,
    five_hour: window(fiveHour),
    seven_day: isWeeklyMissing ? null : window(sevenDay),
    fable_week: window(USAGE_READING.fableWeek),
    guard: usageGuard(guard),
    agents: USAGE_READING.agents,
    sessions: USAGE_READING.sessions,
    updated_at: USAGE_READING.updatedAt,
  };
}

/** The usage advanced JSON. */
export function usageAdvanced() {
  const now = Date.now();
  return {
    state_file: "C:\\Signal\\tools\\usage\\.state\\usage.json",
    errors_file: "C:\\Signal\\tools\\usage\\.state\\errors.log",
    errors_tail: [
      "2026-12-15 13:58 status line: no rate_limits field in the payload",
      "2026-12-15 14:01 <img src=x onerror=alert(1)> stays text",
    ],
    sessions: [
      { id: "4f1c9a77-0d3e-4c56-9a1b-2d7e8f0a1b22", agents: 3, updated_at: iso(now - 3 * 60000) },
      { id: "b8e20c11-77aa-4d90-8c3f-91e0d4f6a7c5", agents: 2, updated_at: iso(now - 9 * 60000) },
    ],
  };
}

/** The sessions view JSON (details the SSE tree drops), for the mock tree's managers. */
export function sessionsView() {
  const at = iso(Date.now() - 60000);
  const detail = (folder, next, pending = null) => ({
    worktree: `C:\\Signal\\.claude\\worktrees\\${folder}`,
    worktree_folder: folder,
    next_step: next,
    pending_approval: pending,
    updated_at: at,
  });
  return {
    agents: {
      "mgr-jobs": detail(
        "job-applications",
        "Send the follow-up to the data analyst role",
        "mcp__mail__send",
      ),
      "mgr-build": detail("m2-u06", "Review the sessions page against its mockup"),
      "mgr-review": detail("digest-template", "Wait for your read of the draft"),
      "mgr-queued": { ...detail("weekly-plan", ""), worktree: null, worktree_folder: null },
    },
  };
}

/** The sessions advanced JSON. */
export function sessionsAdvanced() {
  return { on_record: 14, live: 2, worktrees: ".claude/worktrees", handoff_pct: 75 };
}

const KINDS = ["asked", "allowed", "saved", "sent", "reply", "switched", "setup"];

/** A seeded activity log for a tool, newest first (25 rows so `Show 20 more` has a page). */
export function seedActivity(tool) {
  const now = Date.now();
  return Array.from({ length: 25 }, (_, index) => ({
    // The last five rows are from earlier days, so `Show 20 more` shows dated rows.
    at: iso(index < 20 ? now - (index + 1) * 7 * MS_PER_MINUTE : now - (index - 18) * MS_PER_DAY),
    kind: KINDS[index % KINDS.length],
    text:
      index === 1 ? "<b>not bold</b>: markup stays text" : `${tool}: example event ${index + 1}`,
  }));
}
