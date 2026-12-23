// The mock's Sleep mode page (plan m2-u09 part D): the provider's `view` and `advanced` (what
// `sleepmode status --json` plus the lighting files say), the page's three settings rows, and a
// fake run of Sleep now and Wake (actions/mock-run.mjs asks `run`). One shared object, so a run
// changes what the next poll shows. Nothing here touches a real screen or light.
// Flag: --hw-sleep awake|asleep|asleep-no-wake|keeper-down|lights-off|no-openrgb|never|error
//   awake (default): woken by schedule this morning; error: the state file is malformed.
const MS_PER_HOUR = 3_600_000;
const SETTINGS_FILE = "tools/sleepmode/sleepmode.toml";
const DEFAULT_EXE = "C:\\Users\\you\\AppData\\Local\\Programs\\OpenRGB\\OpenRGB.exe";
const RESTORE_LINE = "OpenRGB loaded the `day` profile";
const SLEEP_LINE = "OpenRGB turned off 3 of 4 devices";
const SLEEP_NOTE = "OpenRGB couldn't turn off desk lamp: no host-side lighting control";
// Copied from sleepmode's schedule/wake_time.py and the console's actions/sleep_plans.py.
const CLOCK_TIME = /^\s*(\d{1,2})(?::(\d{2}))?\s*(?:([ap])\.?\s*m\.?)?\s*$/i;
const ISO_TIME = /^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2})?)?$/;
const MAX_WAKE_CHARS = 40;
export const BAD_WAKE_TIME = "not a time sleepmode reads: use 07:00, 7am or an ISO date-time";
const READ_ERROR = {
  ok: false,
  error:
    "the state couldn't be read: state.json is malformed: Expecting value: line 1 column 1 (char 0)",
  fix: "Run sleepmode wake in a terminal; it rewrites the state file.",
};

const iso = (ms) => new Date(ms).toISOString();
// The state file's times are naive local ISO (no zone).
const naive = (ms) => iso(ms - new Date(ms).getTimezoneOffset() * 60_000).slice(0, 19);

const MONITORS = [
  {
    device_name: "\\\\.\\DISPLAY1",
    friendly_name: "MAIN-27",
    method: "ddc-off",
    detail: "read back: off",
    is_projector: false,
  },
  {
    device_name: "\\\\.\\DISPLAY2",
    friendly_name: "",
    method: "black-window",
    detail: "DDC/CI read failed",
    is_projector: false,
  },
  {
    device_name: "\\\\.\\DISPLAY3",
    friendly_name: "PROJ-1",
    method: "night-sky",
    detail: "",
    is_projector: true,
  },
];

/** The next local `hh:00` after `from`, as epoch ms. */
function nextClock(from, hour) {
  const at = new Date(from);
  at.setHours(hour, 0, 0, 0);
  return at.getTime() <= from ? at.getTime() + 24 * MS_PER_HOUR : at.getTime();
}

/** Whether the server's wake-time check lets `value` through (blank means no wake time). */
export function wakeAtError(value) {
  if (value === undefined || value === null) return null;
  if (typeof value !== "string" || value.length > MAX_WAKE_CHARS) return BAD_WAKE_TIME;
  const text = value.trim();
  if (!text || CLOCK_TIME.test(text) || ISO_TIME.test(text)) return null;
  return BAD_WAKE_TIME;
}

function startStatus(mode) {
  const now = Date.now();
  const status = {
    asleep: false,
    since: null,
    wake_at: null,
    woke_at: null,
    woke_by: null,
    keeper_running: false,
    monitors: [],
    lighting: [],
    notes: [],
  };
  if (mode === "never" || mode === "error") return status;
  if (mode.startsWith("asleep") || mode === "keeper-down") {
    return {
      ...status,
      asleep: true,
      since: naive(now - 2 * MS_PER_HOUR),
      wake_at: mode === "asleep-no-wake" ? null : naive(nextClock(now, 7)),
      keeper_running: mode !== "keeper-down",
      monitors: MONITORS,
      lighting: [SLEEP_LINE],
      notes: [SLEEP_NOTE],
    };
  }
  const wokeAt = nextClock(now, 7) - 24 * MS_PER_HOUR;
  return {
    ...status,
    since: naive(wokeAt - 8.5 * MS_PER_HOUR),
    woke_at: naive(wokeAt),
    woke_by: "schedule",
    monitors: MONITORS,
    lighting: [SLEEP_LINE, RESTORE_LINE],
  };
}

function settingRows(mode) {
  const row = (id, type, value, description, level = "basic", extra = {}) => ({
    id,
    file: SETTINGS_FILE,
    group: "",
    value,
    default: value,
    type,
    level,
    description,
    hint: "",
    min: null,
    max: null,
    choices: null,
    choices_from: null,
    unit: null,
    is_placeholder: false,
    ...extra,
  });
  return [
    row(
      "lighting.enabled",
      "bool",
      mode !== "lights-off",
      "Turn RGB lights off in sleep mode (needs OpenRGB)",
    ),
    row("lighting.openrgb_path", "str", "", "Path to OpenRGB.exe"),
    row(
      "input.mouse_move_px",
      "int",
      20,
      "How far the mouse must move to wake the screens",
      "advanced",
      { min: 1, max: 500, unit: "pixels" },
    ),
  ];
}

let shared = null;

/** The Sleep mock the page routes made (they are set up before any action runs). */
export function currentSleepMock() {
  if (!shared) throw new Error("the Sleep mock is made with the tool pages' routes");
  return shared;
}

/** The one Sleep mode mock, made from the mock's `args` on first call. */
export function getSleepMock(args) {
  if (shared) return shared;
  const mode = typeof args["hw-sleep"] === "string" ? args["hw-sleep"] : "awake";
  const status = startStatus(mode);
  const settings = settingRows(mode);
  const value = (id) => settings.find((row) => row.id === id)?.value;
  shared = {
    settings,
    /** The provider's `view` part. */
    view() {
      if (mode === "error") return READ_ERROR;
      const path = value("lighting.openrgb_path") || DEFAULT_EXE;
      const lights = {
        enabled: value("lighting.enabled") === true,
        openrgb_path: path,
        openrgb_found: mode !== "no-openrgb",
        config_error: null,
      };
      return { ok: true, data: { ...status, lights } };
    },
    /** The provider's `advanced` part. */
    advanced: () => ({
      ok: true,
      data: {
        state_file: "tools/sleepmode/.state/state.json",
        log: "tools/sleepmode/.state/sleepmode.log",
        projector_match: "PROJ-1",
        projector_match_from: "whiteboard.toml",
        asleep: status.asleep,
        wake_at: status.wake_at,
        keeper_running: status.keeper_running,
      },
    }),
    /** A fake Sleep now or Wake: changes the status and says what the server would. */
    run(action, wakeAt) {
      const now = Date.now();
      if (action === "sleep.on") {
        const text = (wakeAt ?? "").trim();
        // shortcut: the mock always wakes at the next 07:00 whatever was typed; parse the text if a shot needs it.
        Object.assign(status, startStatus("asleep"), {
          since: naive(now),
          wake_at: text ? naive(nextClock(now, 7)) : null,
        });
        return { result: "Sleep mode is on." };
      }
      Object.assign(status, startStatus("awake"), {
        since: status.since,
        woke_at: naive(now),
        woke_by: "request",
        lighting: [...status.lighting, RESTORE_LINE],
        notes: [],
      });
      return { result: "Awake: the screens are back." };
    },
  };
  return shared;
}
