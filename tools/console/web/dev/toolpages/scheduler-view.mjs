// Builds the Scheduler provider's `view` JSON (plan m2-u11 section 2.2-2.3) from the mock's
// in-memory state: the four sources merged into rows, each with its state, then sorted. The
// same rules as the console's Python merge (`_rows/item_rows.py`, `_rows/other_rows.py`, `_rows/merge.py`), so
// the page sees the real shape. Pure: no clock, no IO.
import { schedulerCaps, setupCaps, toolCaps, waitCaps } from "./scheduler-caps.mjs";

const SETUP_WORDS = {
  logon: "At logon",
  daily: "Daily (Task Scheduler)",
  interval: "Repeating (Task Scheduler)",
};
const BLOCKING = new Set(["not_approved", "changed"]);

const checkedWords = (checked) => {
  if (!checked) return null;
  return checked.method === "subscribe"
    ? "Arrives as it happens"
    : `Checked every ${checked.minutes} minutes`;
};

const row = (fields) => ({
  kind: "row",
  item_id: null,
  agent: null,
  tool: null,
  tool_name: "",
  name: "",
  trigger_words: "",
  checked_words: null,
  next_run: null,
  since: null,
  last_run: null,
  ended_words: null,
  can_pause: false,
  can_run_now: false,
  is_logon: false,
  can_remove: false,
  can_edit: false,
  can_restore: false,
  is_protected: false,
  why_not: { pause: null, run: null, remove: null, edit: null },
  when: null,
  options: [],
  remove_impact: null,
  changed_outside: null,
  item: null,
  ...fields,
});

function itemState(item, approval) {
  const isTime = item.trigger.kind === "time";
  if (item.ended || (isTime && !item.next_run && !item.paused)) return "ended";
  if (item.paused) return "paused";
  if (item.action.kind === "tool_command" && BLOCKING.has(approval)) return "blocked";
  if (item.next_run) return "scheduled";
  return item.checked ? "watching" : "ended";
}

function itemFields(item, approval) {
  const { trigger_words, checked, next_run, last_run, ended, ...stored } = item;
  return {
    trigger_words,
    checked_words: checkedWords(checked),
    next_run: item.paused ? null : next_run,
    last_run,
    ended_words: ended,
    state: itemState(item, approval),
    item: stored,
    item_id: item.id,
    can_pause: true,
    can_run_now: true,
  };
}

/** Scheduler rows, agent rows (a wait joined to its item) and ended rows for waits whose item is gone. */
function schedulerRows({ items, waits }, approval) {
  const waitOf = new Map(waits.map((wait) => [wait.item_id, wait]));
  const rows = items.map((item) => {
    const wait = waitOf.get(item.id);
    const base = itemFields(item, approval);
    if (!item.owner.startsWith("agent:")) {
      return row({
        key: `scheduler:${item.id}`,
        source: "scheduler",
        source_label: "Scheduler",
        id: item.id,
        name: item.name,
        ...base,
        ...schedulerCaps(),
      });
    }
    const agent = wait?.agent ?? item.owner.slice("agent:".length);
    return row({
      key: wait ? `wait:${wait.id}` : `scheduler:${item.id}`,
      source: "agent",
      source_label: agent,
      id: wait?.id ?? item.id,
      agent,
      name: `Waiting for: ${wait ? wait.what : item.trigger_words}`,
      since: wait?.since ?? null,
      ...base,
      can_pause: false,
      can_run_now: false,
      ...waitCaps({
        isEnded: base.state === "ended",
        isGone: false,
        isEvent: item.trigger.kind !== "time",
      }),
    });
  });
  const itemIds = new Set(items.map((item) => item.id));
  for (const wait of waits.filter((w) => !itemIds.has(w.item_id))) {
    rows.push(
      row({
        key: `wait:${wait.id}`,
        source: "agent",
        source_label: wait.agent,
        id: wait.id,
        agent: wait.agent,
        name: `Waiting for: ${wait.what}`,
        since: wait.since,
        state: "ended",
        ended_words: "its schedule is gone",
        ...waitCaps({ isEnded: true, isGone: true, isEvent: false }),
      }),
    );
  }
  return rows;
}

function toolRows({ tool, label, schedules }) {
  return schedules.map((s) =>
    row({
      key: `tool:${tool}:${s.id}`,
      source: "tool",
      source_label: label,
      id: s.id,
      tool,
      name: s.name,
      trigger_words: "its own timer",
      next_run: s.paused ? null : s.next_run,
      last_run: s.last_run
        ? { at: s.last_run, result: s.last_result, reason: s.last_detail ?? "", link: null }
        : null,
      state: s.paused ? "paused" : s.next_run ? "scheduled" : "not_running",
      changed_outside: s.changed_outside ?? null,
      ...toolCaps(s, label),
    }),
  );
}

function setupRow(task, platform) {
  const isLogon = task.trigger === "logon";
  let state = isLogon
    ? task.running
      ? "on"
      : "not_running"
    : task.next_run
      ? "scheduled"
      : "not_running";
  if (task.state === "missing") state = "missing";
  if (task.state === "off") state = "paused";
  const words = platform === "linux" && !isLogon ? "systemd timer" : SETUP_WORDS[task.trigger];
  return row({
    key: `setup:${task.tool}`,
    source: "setup",
    source_label: "Setup",
    id: task.tool,
    tool: task.tool,
    tool_name: task.name ?? "",
    name: task.task,
    trigger_words: words,
    next_run: task.state === "on" ? task.next_run : null,
    state,
    is_logon: isLogon,
    changed_outside: task.outside ?? null,
    ...setupCaps(task, platform),
    last_run:
      !isLogon && task.last_run
        ? { at: task.last_run, result: task.last_result, reason: "", link: null }
        : null,
  });
}

const rank = (r) => {
  if (r.kind === "error") return 1;
  if (r.next_run) return 0;
  if (r.state === "watching") return 1;
  return r.is_logon ? 3 : 2;
};
const sortName = (r) => (r.name || r.trigger_words || "").toLowerCase();

/** Rows sorted per ds7 2.2: next run, then watching and errors, then the rest, then logon tasks. */
export function sortRows(rows) {
  return [...rows].sort(
    (a, b) =>
      rank(a) - rank(b) ||
      (a.next_run ?? "").localeCompare(b.next_run ?? "") ||
      sortName(a).localeCompare(sortName(b)) ||
      a.key.localeCompare(b.key),
  );
}

const errorRow = (source, id, label, error) => ({
  kind: "error",
  key: `error:${id}`,
  source,
  source_label: label,
  error,
});

/** The whole `view` part for the mock's state and scenario flags (`listfail`, `srcfail`, `empty`). */
export function buildView(st, { scenario, approval, check, commands = {}, platform = "windows" }) {
  if (scenario === "empty")
    return {
      rows: [],
      check,
      approval: approvalPart(approval),
      commands,
      caps: CAPS,
      platform,
      failed_sources: [],
    };
  const failed = [];
  const rows = [];
  if (scenario === "listfail") {
    failed.push("scheduler");
    rows.push(
      errorRow(
        "scheduler",
        "scheduler",
        "Scheduler",
        "Couldn't read Scheduler: scheduler exited 1: items.json is not valid JSON",
      ),
    );
  } else {
    rows.push(...schedulerRows(st, approval));
  }
  for (const tool of st.tools) {
    if (scenario === "srcfail" && tool.tool === "trading-desk") {
      failed.push(tool.tool);
      rows.push(
        errorRow(
          "tool",
          tool.tool,
          tool.label,
          `${tool.label} couldn't be read: daemon socket refused the connection`,
        ),
      );
    } else rows.push(...toolRows(tool));
  }
  rows.push(...st.setup.map((task) => setupRow(task, platform)));
  return {
    rows: sortRows(rows),
    check,
    approval: approvalPart(approval),
    commands,
    caps: CAPS,
    platform,
    failed_sources: failed,
  };
}

const CAPS = {
  global_runs_per_hour: 30,
  min_interval_minutes: 5,
  catchup_hours: 12,
  five_hour_pct: 90,
  weekly_pct: 90,
};
const approvalPart = (state) => ({
  state,
  approved_at: state === "approved" ? "2026-12-10T14:02:00-05:00" : null,
  error: null,
});
