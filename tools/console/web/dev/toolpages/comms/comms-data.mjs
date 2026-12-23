// Canned data shared by the comms group's mock pages (mock-comms.mjs): times built from
// today's date (so Today, `now` and `ended` work at any hour), each tool's status row and
// the activity seed (the settings rows are in comms-settings.mjs). Shaped as the console server's
// /api/tools/<tool>/page parts (console/server/tool_pages/comms).
const MS_PER_MINUTE = 60_000;
const MS_PER_HOUR = 60 * MS_PER_MINUTE;

/** The comms tools the mock answers for, by id (the folder name under toolpages/comms). */
export const COMMS_TOOLS = {
  mail: "Gmail",
  calendar: "Google Calendar",
  rcs: "Text messages",
  "mail-digest": "Mail digest",
  brief: "Brief",
};

const REGISTRY = {
  mail: { mcp: ["mail"], stateFolder: "tools/mail/.state", autostart: null },
  calendar: {
    mcp: ["calendar"],
    stateFolder: "tools/calendar/.state",
    autostart: {
      name: "Signal calendar agenda cache",
      running: false,
      when: { kind: "interval", minutes: 10 },
    },
  },
  rcs: {
    mcp: ["rcs"],
    stateFolder: "tools/rcs/.state",
    autostart: { name: "Signal rcs daemon", running: true, when: { kind: "logon" } },
  },
  "mail-digest": {
    mcp: [],
    stateFolder: "tools/mail-digest/.state",
    autostart: {
      name: "Signal mail digest",
      running: false,
      when: { kind: "daily", times: ["07:00"] },
    },
  },
  brief: {
    mcp: ["brief"],
    hooks: ["UserPromptSubmit"],
    stateFolder: "tools/brief/.state",
    autostart: null,
  },
};

const iso = (ms) => new Date(ms).toISOString();

/** An ISO time at `hour:minute` today (or `days` from today). */
export function todayAt(hour, minute, days = 0) {
  const date = new Date();
  date.setDate(date.getDate() + days);
  date.setHours(hour, minute, 0, 0);
  return iso(date.getTime());
}

/** A local `YYYY-MM-DD` date `days` from today (an all-day event's start). */
export function dateOnly(days) {
  const date = new Date();
  date.setDate(date.getDate() + days);
  const pad = (n) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** An ISO time `minutes` ago. */
export const minutesAgo = (minutes) => iso(Date.now() - minutes * MS_PER_MINUTE);

const BASE_ROW = (tool, words) => ({
  id: tool,
  name: COMMS_TOOLS[tool],
  // Setup lists calendar and brief for Windows and Linux (tools.json); the rest Windows only.
  platform: ["calendar", "brief"].includes(tool) ? "Windows + Linux (untested)" : "Windows",
  supported_here: true,
  setup_status: "done",
  state: "active",
  words,
  fix: null,
  command: null,
  wired: true,
  detected: false,
  venv_hint: null,
  active: true,
});

/** A tool's `setup status --json` row for a scenario's words and the `--page-health` flag. */
export function statusRow(tool, words, down, health) {
  const base = BASE_ROW(tool, words);
  if (down)
    return { ...base, state: "down", words: down.words, fix: down.fix, command: down.command };
  if (health === "down") {
    return {
      ...base,
      state: "down",
      words: "installed, not answering",
      fix: "Check again.",
      command: null,
    };
  }
  if (health === "not-wired") return { ...base, wired: false };
  if (health === "off") return { ...base, active: false };
  if (health === "not-set-up") {
    return { ...base, state: "not_set_up", setup_status: "", words: "not set up", wired: false };
  }
  return base;
}

/** When the tool's scheduled task runs next (the calendar's cache refresh, the digest's 07:00). */
function nextRunOf(tool) {
  if (tool === "calendar") return iso(Date.now() + 10 * MS_PER_MINUTE);
  if (tool !== "mail-digest") return null;
  const next = new Date();
  next.setHours(7, 0, 0, 0);
  if (next.getTime() <= Date.now()) next.setDate(next.getDate() + 1);
  return iso(next.getTime());
}

/** A tool's `status` part data. */
export function statusData(tool, row, checkedAt, isDaemonRunning = true) {
  const facts = REGISTRY[tool];
  return {
    row,
    checked_at: iso(checkedAt),
    mcp: facts.mcp,
    hooks: facts.hooks ?? [],
    autostart: facts.autostart
      ? {
          name: facts.autostart.name,
          state: "on",
          when: facts.autostart.when,
          running: tool === "rcs" ? isDaemonRunning : facts.autostart.running,
          next_run: nextRunOf(tool),
          last_run: iso(Date.now() - 2 * MS_PER_HOUR),
          last_result: "ok",
        }
      : null,
    autostart_error: null,
    state_folder: facts.stateFolder,
  };
}

/** A seeded activity log: the spec's example rows, newest first. */
export function seedActivity(tool) {
  const rows = {
    mail: [
      [2, "mail", "5 new in personal", { account: "personal", direction: "in" }],
      [30, "mail", "2 sent from personal", { account: "personal", direction: "out" }],
      [50, "asked", 'Main asked to use mail_send_draft: "Re: Budget model" to dana@example.com'],
      [50, "allowed", "you allowed it"],
      [1500, "mail", "work: needs sign-in → ok", { account: "work" }],
      [2900, "saved", "Settings: send.confirm → On"],
    ],
    calendar: [
      [4, "sync", "synced: 8 events, 1 calendar skipped (Family)"],
      [40, "asked", "Main asked to use calendar_update: Website team → Tue 13:00"],
      [40, "allowed", "you allowed it"],
      [1500, "calendar", "event added by Main: Dentist (Sat)"],
      [2900, "sync", "sync failed: Google didn't answer in 20 s"],
    ],
    "mail-digest": [
      [
        60,
        "review",
        "review flag: life/projects/budget/plan.md (the guard couldn't check an edit)",
      ],
      [60, "run", "run ended: worked · $0.42"],
      [1500, "run", "run ended: worked"],
      [2900, "saved", "Settings: RunTimes → 07:00"],
    ],
    brief: [
      [3, "logged", "logged W3: Approve or deny the push for M2 wave 0 (managed)"],
      [5, "logged", "logged N12: Texts from Mom (rcs)"],
      [20, "logged", "logged D7: Moved the website team meeting (session)"],
      [400, "logged", "logged N11, H5"],
      [2900, "away", "away off"],
    ],
    rcs: [
      [12, "texts", "new texts: Mom"],
      [34, "texts", "new texts: group · Dad, Sam"],
      [70, "asked", "Main asked to use rcs_notify · allowed by you"],
      [1500, "sync", "phone unreachable → responding"],
    ],
  }[tool];
  return rows.map(([minutes, kind, text, tags]) => ({
    at: minutesAgo(minutes),
    kind,
    text,
    ...(tags ? { tags } : {}),
  }));
}
