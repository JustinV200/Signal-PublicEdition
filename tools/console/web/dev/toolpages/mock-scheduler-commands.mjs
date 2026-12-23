// The Scheduler mock's allowed-commands routes (plan m2-u11 part D): GET /api/scheduler/commands
// (the page's `advanced` part has the same shape) and POST /api/scheduler/commands, which stands
// in for the desktop dialog. In-memory only; nothing here touches the real scheduler.
//   --sched-dialog allow|deny|timeout   what the owner "answers" 2 s after a Save or Approve:
//        allow saves the list and marks it approved; deny and timeout refuse it (timeout adds
//        `timed_out: true`). A list whose entry doesn't start with a tool CLI is refused at once
//        with `commands.<name>`, as the scheduler's loader would.
import { at } from "./scheduler-time.mjs";

const DIALOG_DELAY_MS = 2000;
const TOOL_CLIS = [
  "analysis-chamber",
  "audiohub",
  "brief",
  "calendar",
  "mail",
  "mail-digest",
  "rcs",
  "sleepmode",
  "trading-desk",
  "usage",
  "whiteboard",
];
const CAPS = {
  global_runs_per_hour: 30,
  min_interval_minutes: 5,
  catchup_hours: 12,
  five_hour_pct: 90,
  weekly_pct: 90,
};

/** The saved list, which the schedules in scheduler-items.mjs name. */
const seedList = () => ({
  "mail-digest-run": ["mail-digest", "run"],
  "whiteboard-todo-sync": ["whiteboard", "todo", "sync", "--if-running"],
  "wake-the-room": ["sleepmode", "wake"],
});

/**
 * `{ list, state, approvedAt }` for the `--sched-approval` flag. `changed` means someone edited
 * config.toml by hand, so it also holds an entry the loader refuses (it names a shell).
 */
export function seedCommands(approval) {
  const list = seedList();
  if (approval === "changed") list["old-script"] = ["powershell", "-File", "cleanup.ps1"];
  return {
    list,
    state: approval,
    approvedAt: approval === "approved" ? "2026-12-10T14:02:00-05:00" : null,
  };
}

/** The `advanced` part's data (and GET /api/scheduler/commands). */
export function advancedData(cmds, items) {
  const usedBy = {};
  for (const item of items) {
    if (item.action.kind === "tool_command")
      usedBy[item.action.command] = (usedBy[item.action.command] ?? 0) + 1;
  }
  return {
    commands: cmds.list,
    state: cmds.state,
    approved_at: cmds.approvedAt,
    error: null,
    tool_clis: TOOL_CLIS,
    used_by: usedBy,
    caps: CAPS,
    config_path: "tools/scheduler/config.toml",
  };
}

/** The refusals the loader would give: an entry that doesn't start with a tool CLI. */
function entryErrors(list) {
  const errors = {};
  for (const [name, argv] of Object.entries(list)) {
    if (!Array.isArray(argv) || !TOOL_CLIS.includes(argv[0]))
      errors[`commands.${name}`] = `It must start with a Signal tool CLI: ${TOOL_CLIS.join(", ")}.`;
  }
  return errors;
}

/** POST /api/scheduler/commands over `cmds`; answers through `json` after the dialog delay. */
export function makeCommandsRoute(cmds, { dialog, record }) {
  let isWaiting = false;
  return function post(res, body, json) {
    if (isWaiting)
      return json(res, 409, { error: "the desktop dialog is already up; answer it first" });
    const errors = entryErrors(body.commands ?? {});
    if (Object.keys(errors).length) return json(res, 200, { ok: false, errors, timed_out: false });
    isWaiting = true;
    setTimeout(() => {
      isWaiting = false;
      if (dialog === "allow") {
        cmds.list = body.commands;
        cmds.state = "approved";
        cmds.approvedAt = at(0, new Date().getHours(), new Date().getMinutes());
        record("setup", `allowed commands approved (${Object.keys(cmds.list).length})`);
        return json(res, 200, { ok: true, commands: cmds.list, timed_out: false });
      }
      const words = "Not saved: the desktop dialog wasn't allowed.";
      record("setup", `allowed commands not changed: ${words}`);
      json(res, 200, { ok: false, errors: { commands: words }, timed_out: dialog === "timeout" });
    }, DIALOG_DELAY_MS);
  };
}
