// Canned data for the Scheduler page's mock (mock-scheduler.mjs), part 2: the contract tools'
// `<tool> schedules --json` rows, setup's `autostart` rows, the activity seed and the status part.
// The items and waits are in scheduler-items.mjs, the history in scheduler-history.mjs.
import { at } from "./scheduler-time.mjs";

// ---- Contract tools and setup rows (what the provider reads from `<tool> schedules` and setup) ----
const contract = (tool, label, rows) => ({ tool, label, schedules: rows });
const PARIS = "Europe/Paris";
const dayWhen = (value) => ({ kind: "time_of_day", value, tz: PARIS });
// A contract v2 schedule: the capability flags, the words for a flag that's off, its `when`.
const v2 = (fields) => ({
  version: 2,
  last_detail: null,
  paused: false,
  can_pause: false,
  can_run_now: false,
  can_remove: false,
  can_edit: false,
  why_not: {},
  when: null,
  options: [],
  ...fields,
});

/** `<tool> schedules --json` rows for the two contract tools. */
export function seedTools() {
  return [
    contract("trading-desk", "Trading desk", [
      v2({
        id: "research",
        name: "Research timer",
        next_run: at(0, 23, 59),
        last_run: at(0, 6, 30),
        last_result: "ok",
        last_detail: "14 symbols refreshed",
        can_edit: true,
        when: dayWhen("23:59"),
        why_not: {
          pause: "the research timer can't be paused",
          run: "research runs on its own",
          remove: "the research timer is part of the desk",
        },
      }),
      v2({
        id: "market",
        name: "Market schedule",
        next_run: at(1, 9, 25),
        last_run: at(0, 9, 25),
        last_result: "failed",
        last_detail: "broker API timed out after 30 s",
        can_pause: true,
        can_run_now: true,
        can_edit: true,
        when: dayWhen("09:25"),
        why_not: { remove: "the market schedule is part of the desk" },
      }),
      v2({
        id: "premarket",
        name: "Pre-market research",
        next_run: null,
        last_run: null,
        last_result: null,
        why_not: {
          pause: "it has no timer of its own",
          run: "it has no timer of its own",
          remove: "it has no timer of its own",
          edit: "it has no time to change",
        },
      }),
    ]),
    contract("sleepmode", "Sleep mode", [
      v2({
        id: "wake",
        name: "Wake",
        next_run: at(1, 7),
        last_run: at(0, 7),
        last_result: null,
        last_detail: "woken by the keyboard",
        can_run_now: true,
        can_remove: true,
        can_edit: true,
        when: { kind: "datetime", value: at(1, 7).slice(0, 16), tz: null },
        why_not: { pause: "a wake can't be paused; remove it instead" },
      }),
    ]),
  ];
}

const setup = (tool, task, trigger, state, extra = {}) => ({
  tool,
  task,
  trigger,
  state,
  running: false,
  next_run: null,
  last_run: null,
  last_result: null,
  protected: null,
  impact: null,
  when: { kind: trigger === "logon" ? "logon" : trigger === "daily" ? "daily" : "interval" },
  ...extra,
});
const PROTECTED = "the console is how you use Signal; removing it would lock you out";
const daily = (...times) => ({ kind: "daily", times });

/** `setup autostart --json` rows. */
export function seedSetup() {
  return [
    setup("calendar", "Signal calendar agenda cache", "interval", "on", {
      name: "Google Calendar",
      next_run: at(0, 23, 10),
      last_run: at(0, 13, 55),
      last_result: "ok",
      when: { kind: "interval", minutes: 120 },
    }),
    setup("mail-digest", "Signal mail digest", "daily", "on", {
      name: "Daily mail digest",
      next_run: at(1, 7),
      last_run: at(0, 7),
      last_result: "ok",
      when: daily("07:00"),
      impact: "The 7:00 digest of your mail stops.",
      outside: "Task Scheduler runs it at 07:30; Signal's settings say 07:00",
    }),
    setup("whiteboard", "Signal whiteboard TODO sync", "daily", "missing", {
      name: "Projector whiteboard",
      last_run: at(-1, 6),
      last_result: "failed",
      when: daily("06:00"),
    }),
    setup("jobhunt", "Signal job applications", "daily", "off", {
      name: "Job-application runner",
      last_run: at(-3, 6, 30),
      last_result: "ok",
      when: daily("07:00", "12:00", "19:00"),
      impact: "Job postings stop being checked.",
    }),
    setup("console", "Signal console (Signal, port 8790)", "logon", "on", {
      name: "Task console",
      running: true,
      protected: PROTECTED,
    }),
    setup("rcs", "Signal rcs daemon", "logon", "missing", { name: "Text messages (rcs)" }),
    setup("scheduler", "Signal scheduler daemon", "logon", "on", {
      running: true,
      protected: "the scheduler runs everything on this page; removing it stops every schedule",
    }),
    setup("analysis-chamber", "Signal analysis-chamber daemon", "logon", "on", { running: true }),
    setup("trading-desk", "Signal trading-desk daemon", "logon", "on", {
      running: true,
      impact: "The trading desk stops watching the market until you set it up again.",
    }),
    setup("sessions", "Signal sessions daemon", "logon", "on", {
      running: true,
      protected: "every agent runs through the sessions daemon; removing it stops them all",
    }),
  ];
}

/** The activity log's seed (newest first). */
export function seedActivity() {
  const row = (when, kind, text) => ({ at: when, kind, text });
  return [
    row(at(0, 13, 55), "wait", "Main waits: an hour passes, then check the digest"),
    row(at(0, 8), "ran", "Morning brief: sent to Main"),
    row(at(0, 7), "ran", "Digest run: mail-digest run: digest sent (2 mails)"),
    row(at(-1, 16, 20), "failed", "PR 118 watch: gh exited 1: HTTP 502 from api.github.com"),
    row(at(-2, 18), "skipped", "Weekly review manager: near the usage limit: 5-hour window at 92%"),
  ];
}

/** The scheduler's `status` part data for a check result. */
export function statusData(check, checkedAt) {
  const isDown = !check.ok;
  return {
    row: {
      id: "scheduler",
      name: "Scheduler",
      platform: "Windows + Linux (untested)",
      supported_here: true,
      setup_status: "done",
      state: isDown ? "down" : "active",
      words: check.words,
      fix: check.fix,
      command: check.command,
      wired: true,
      detected: false,
      venv_hint: null,
      active: true,
    },
    checked_at: new Date(checkedAt).toISOString(),
    mcp: ["scheduler"],
    hooks: [],
    autostart: {
      name: "Signal scheduler daemon",
      state: "on",
      running: !isDown,
      next_run: null,
      last_run: null,
      last_result: null,
      when: { kind: "logon" },
    },
    autostart_error: null,
    state_folder: "tools/scheduler/.state",
  };
}
