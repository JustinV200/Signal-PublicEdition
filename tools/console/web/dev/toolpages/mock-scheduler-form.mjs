// The Scheduler mock's form routes (plan m2-u11 part C, m2-u12 part C): POST
// /api/scheduler/preview, /save and /test-run. Not the real validator: it knows the time
// schedules' shapes (and, through scheduler-events.mjs, the event kinds') well enough to give
// the form field errors keyed like the scheduler's (`trigger.cron`, `action.prompt`) and
// plausible next runs, so every form state can be seen without the daemon. Save adds or changes
// an item in the mock's in-memory list; a test run lands a history record under
// `test:<request id>` 3 s later.
import {
  checkedOf,
  describeEvent,
  eventErrors,
  feedsItselfWords,
  isEventKind,
  loopWords,
  notifyErrors,
} from "./scheduler-events.mjs";
import { MAIN } from "./scheduler-items.mjs";

const TEST_RESULT_DELAY_MS = 3000;
const MIN_INTERVAL_MINUTES = 5;
const WEEKDAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const CLOCK = /^([01]\d|2[0-3]):[0-5]\d$/;
const hex = (n) =>
  Math.random()
    .toString(16)
    .slice(2, 2 + n)
    .padEnd(n, "0");

const sayClock = (time) => {
  const [h, m] = time.split(":").map(Number);
  return `${h % 12 || 12}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
};

/** Field errors for a time trigger, keyed `trigger.<field>`. */
function triggerErrors(t) {
  const err = {};
  if (t?.kind !== "time") return { "trigger.kind": "Pick one of: time." };
  if (t.schedule === "once") {
    if (!(Date.parse(t.at) > Date.now()))
      err["trigger.at"] = Number.isNaN(Date.parse(t.at))
        ? "Give a date and time as YYYY-MM-DDTHH:MM, such as 2026-12-20T08:00."
        : "That time has already passed.";
  } else if (t.schedule === "every") {
    const unit = "minutes" in t ? "minutes" : "hours";
    const minutes = Number(t[unit]) * (unit === "hours" ? 60 : 1);
    if (!Number.isInteger(Number(t[unit])) || !(Number(t[unit]) > 0))
      err[`trigger.${unit}`] = `Give ${unit} as a whole number.`;
    else if (minutes < MIN_INTERVAL_MINUTES)
      err[`trigger.${unit}`] = `Repeat every ${MIN_INTERVAL_MINUTES} minutes or longer.`;
  } else if (t.schedule === "cron") {
    const fields = String(t.cron ?? "")
      .trim()
      .split(/\s+/);
    if (fields.length !== 5) err["trigger.cron"] = "Give 5 fields, such as 0 8 * * 1-5.";
    else if (/^\d+$/.test(fields[1]) && Number(fields[1]) > 23)
      err["trigger.cron"] = `The hour field's '${fields[1]}' is out of range (0 to 23).`;
  } else if (["daily", "weekly", "monthly"].includes(t.schedule)) {
    if (!CLOCK.test(t.time ?? ""))
      err["trigger.time"] = "Give a 24-hour time as HH:MM, such as 08:00.";
    if (t.schedule === "weekly" && !(t.days?.length > 0))
      err["trigger.days"] = `Pick one or more days from: ${WEEKDAY_KEYS.join(", ")}.`;
    if (t.schedule === "monthly" && !(Number(t.day) >= 1 && Number(t.day) <= 31))
      err["trigger.day"] = "Give a whole number from 1 to 31.";
  } else err["trigger.schedule"] = "Pick one of: once, every, daily, weekly, monthly, cron.";
  return err;
}

/** The trigger in words, the way `describe()` says it. */
function describe(t) {
  const weekdays = t.days?.join() === "mon,tue,wed,thu,fri";
  switch (t.schedule) {
    case "once":
      return `Once, ${t.at.replace("T", " ")}`;
    case "every":
      return `Every ${t.minutes ?? t.hours} ${"minutes" in t ? "minutes" : "hours"}`;
    case "daily":
      return `Every day at ${sayClock(t.time)}`;
    case "weekly":
      return `${weekdays ? "Weekdays" : `Every ${t.days.join(", ")}`} at ${sayClock(t.time)}`;
    case "monthly":
      return `Day ${t.day} of every month at ${sayClock(t.time)}`;
    default:
      return `Cron: ${t.cron}`;
  }
}

const pad = (n) => String(n).padStart(2, "0");

/** A Date as ISO with the local offset, the form the scheduler prints. */
function isoOf(d) {
  const off = -d.getTimezoneOffset();
  const zone = `${off < 0 ? "-" : "+"}${pad(Math.floor(Math.abs(off) / 60))}:${pad(Math.abs(off) % 60)}`;
  const day = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  return `${day}T${pad(d.getHours())}:${pad(d.getMinutes())}:00${zone}`;
}

const NEXT_RUN_COUNT = 3;
const LOOK_AHEAD_DAYS = 400;

/** The hour and minute a daily, weekly, monthly or cron trigger fires at (09:00 when unreadable). */
function clockOf(t) {
  if (t.schedule === "cron") {
    const [minute, hour] = String(t.cron ?? "")
      .trim()
      .split(/\s+/);
    return [Number(hour) || 0, Number(minute) || 0];
  }
  return CLOCK.test(t.time ?? "") ? t.time.split(":").map(Number) : [9, 0];
}

/** The cron weekday field (`*`, `1-5`, `1,3`, 0 or 7 is Sunday) as a test of a Date; unreadable: any day. */
function cronDays(field = "*") {
  const allowed = new Set();
  for (const part of field.split(",")) {
    const [from, to = from] = part.split("-").map(Number);
    if (!Number.isInteger(from) || !Number.isInteger(to)) return () => true;
    for (let n = from; n <= to; n += 1) allowed.add(n % 7);
  }
  return (d) => allowed.has(d.getDay());
}

/** Whether the daily-style trigger `t` fires on the day `d` (weekly days, monthly day, cron weekday). */
function firesOn(t, d) {
  if (t.schedule === "weekly") return t.days.includes(WEEKDAY_KEYS[(d.getDay() + 6) % 7]);
  if (t.schedule === "monthly") {
    const last = new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate();
    return d.getDate() === Math.min(Number(t.day), last);
  }
  if (t.schedule === "cron") {
    const field = String(t.cron ?? "")
      .trim()
      .split(/\s+/)[4];
    return cronDays(field)(d);
  }
  return true;
}

/** Three plausible next runs: a repeat's steps from now, else the trigger's clock on the days it fires. */
function nextRuns(t) {
  if (t.schedule === "once") return [isoOf(new Date(t.at))];
  if (t.schedule === "every") {
    const stepMs = (t.hours ? Number(t.hours) * 60 : Number(t.minutes)) * 60_000;
    return [1, 2, 3].map((n) => isoOf(new Date(Date.now() + n * stepMs)));
  }
  const [h, m] = clockOf(t);
  const runs = [];
  for (let n = 0; n < LOOK_AHEAD_DAYS && runs.length < NEXT_RUN_COUNT; n += 1) {
    const d = new Date();
    d.setDate(d.getDate() + n);
    d.setHours(h, m, 0, 0);
    if (d.getTime() > Date.now() && firesOn(t, d)) runs.push(isoOf(d));
  }
  return runs;
}

/** Field errors for a whole item (the trigger's and the action's); `items` are the stored ones. */
function itemErrors(item, items) {
  const t = item.trigger;
  const err = isEventKind(t?.kind) ? eventErrors(t, items) : triggerErrors(t);
  const action = item.action ?? {};
  if (action.kind === "notify") Object.assign(err, notifyErrors(action));
  if (action.kind === "prompt_main" || action.kind === "start_manager")
    if (!String(action.prompt ?? "").trim()) err["action.prompt"] = "Fill this in.";
  if (action.kind === "start_manager" && !action.repo) err["action.repo"] = "Fill this in.";
  if (action.kind === "run_skill" && !action.name) err["action.name"] = "Fill this in.";
  if (action.kind === "tool_command" && !action.command) err["action.command"] = "Fill this in.";
  return err;
}

export { describe as describeTime, isoOf, nextRuns, triggerErrors };

/** The form's three routes over the mock's state `st`; `ctx` gives the check, record and clock. */
export function makeFormRoutes(st, { checkOk, check, record, nowIso }) {
  const refused = (errors) => ({ ok: false, errors });
  const writesOff = () => ({ ok: false, error: `Refused: ${check().words}.` });

  function preview(body) {
    const t = body.trigger;
    if (isEventKind(t?.kind)) {
      const errors = eventErrors(t);
      if (Object.keys(errors).length) return refused(errors);
      return {
        ok: true,
        describe: describeEvent(t, st.items),
        next_runs: [],
        checked: checkedOf(t),
      };
    }
    const errors = triggerErrors(t);
    if (Object.keys(errors).length) return refused(errors);
    return {
      ok: true,
      describe: describe(body.trigger),
      next_runs: nextRuns(body.trigger),
      checked: null,
    };
  }

  function save(body) {
    if (!checkOk()) return writesOff();
    const errors = itemErrors(body.item ?? {}, st.items);
    if (Object.keys(errors).length) return refused(errors);
    const edited = body.id ? st.items.find((i) => i.id === body.id) : null;
    if (body.id && !edited) return { ok: false, error: `No schedule with the id ${body.id}.` };
    // These two need the other items or the action, so they come after the field checks.
    const crossErrors = {};
    const loop = loopWords(body.id, body.item.trigger, st.items);
    if (loop) crossErrors["trigger.item"] = loop;
    const feeds = feedsItselfWords(body.item.trigger, body.item.action ?? {});
    if (feeds) crossErrors["trigger.agent"] = feeds;
    if (Object.keys(crossErrors).length) return refused(crossErrors);
    const isEvent = isEventKind(body.item.trigger.kind);
    const words = isEvent
      ? describeEvent(body.item.trigger, st.items)
      : describe(body.item.trigger);
    const first = isEvent ? null : nextRuns(body.item.trigger)[0];
    const target = edited ?? {
      id: `s-${hex(8)}`,
      owner: "owner",
      created_by: "page",
      paused: false,
      last_run: null,
      checked: null,
      ended: null,
    };
    for (const [key, value] of Object.entries(body.item)) {
      if (value === null) delete target[key];
      else target[key] = value;
    }
    Object.assign(target, { trigger_words: words, next_run: target.paused ? null : first });
    target.checked = isEvent ? checkedOf(target.trigger) : null;
    target.name ??= "";
    target.conditions ??= {};
    target.limits ??= {};
    if (!edited) st.items.push(target);
    // An unnamed item's activity row is just the summary, never its id.
    const summary = String(body.summary ?? "saved from this page").slice(0, 200);
    record("saved", target.name ? `${target.name}: ${summary}` : summary);
    return { ok: true, item: { id: target.id, name: target.name } };
  }

  function testRun(body) {
    if (!checkOk()) return writesOff();
    const errors = itemErrors(body.item ?? {}, st.items);
    if (Object.keys(errors).length) return refused(errors);
    const requestId = `r-${hex(12)}`;
    const isNotify = body.item.action?.kind === "notify";
    setTimeout(() => {
      st.history[`test:${requestId}`] = [
        {
          at: nowIso(),
          result: "ran",
          reason: isNotify ? "phone: sent" : "sent to Main",
          link: isNotify ? null : MAIN,
          trigger: isEventKind(body.item.trigger.kind)
            ? describeEvent(body.item.trigger, st.items)
            : describe(body.item.trigger),
        },
      ];
    }, TEST_RESULT_DELAY_MS);
    return { ok: true, request: { request_id: requestId, queued_at: nowIso() } };
  }

  return { preview, save, "test-run": testRun };
}
