// The Scheduler mock's write routes for rows that aren't scheduler items (plan m2-u13b): a tool's
// own schedule (tool-action pause/resume/run/remove, tool-set), one of setup's tasks (setup-task
// pause/resume/remove, setup-task/set) and an agent's wait (wait/edit), over the mock's in-memory
// state. Not the real tools: they change the rows so the page's next read shows the change.
// A successful tool or setup write also emits the console's `schedules` event (as the real
// server does), so open pages re-read at once. `--sched-refuse tool|setup|wait` makes that source's writes answer 502 with words, so the
// page's refusal path can be seen.
import { describeTime, isoOf, nextRuns, triggerErrors } from "./mock-scheduler-form.mjs";
import { EVENT_WAIT_WORDS } from "./scheduler-caps.mjs";

const REFUSALS = {
  tool: "trading-desk: the desk is halted; resume it first",
  setup: "setup: Task Scheduler refused the change (access denied)",
  wait: "the sessions daemon is older than this page; restart it to edit waits",
};
const HHMM = /^([01]\d|2[0-3]):[0-5]\d$/;
const DATETIME = /^\d{4}-\d\d-\d\dT\d\d:\d\d$/;
const MINUTES_WHEN = /^(\d+)min$/;
const MIN_INTERVAL = 5;

/** The mock's `{error}` body (the shape the page's `request` turns into a thrown message). */
const bad = (res, json, status, error) => json(res, status, { error });

/** Tells open pages `tool`'s schedule changed (the console's `schedules` event: {id, tool, at}). */
const announce = (emit, tool) =>
  emit("schedules", {
    id: `sc-${Math.random().toString(16).slice(2, 10)}`,
    tool,
    at: new Date().toISOString(),
  });

/** The next time `HH:MM` (today if still ahead, else tomorrow) as local ISO. */
function nextClock(time) {
  const [h, m] = time.split(":").map(Number);
  const d = new Date();
  d.setHours(h, m, 0, 0);
  if (d.getTime() <= Date.now()) d.setDate(d.getDate() + 1);
  return isoOf(d);
}

/** The write handlers over the mock's state `st`; `record` logs an activity row. */
export function makeSourceRoutes(st, { record, refuse }) {
  /** True (after answering) when `--sched-refuse` names this source. */
  const isRefused = (source, res, json) => {
    if (refuse !== source) return false;
    bad(res, json, 502, REFUSALS[source]);
    return true;
  };

  function toolOf(body) {
    const tool = st.tools.find((t) => t.tool === body.tool);
    return { tool, schedule: tool?.schedules.find((s) => s.id === body.id) };
  }

  /** pause, resume, run or remove one of a tool's schedules. */
  function toolAction(res, body, json, emit) {
    const { tool, schedule } = toolOf(body);
    if (!schedule) return bad(res, json, 400, "no such schedule");
    if (isRefused("tool", res, json)) return;
    if (body.tool === "trading-desk" && body.action !== "remove")
      return bad(res, json, 502, "daemon socket refused the connection");
    if (body.action === "run") {
      schedule.last_run = isoOf(new Date());
      schedule.last_result = "ok";
      schedule.last_detail = "run from the page";
    } else if (body.action === "remove") {
      tool.schedules.splice(tool.schedules.indexOf(schedule), 1);
    } else schedule.paused = body.action === "pause";
    const words = { run: "run now", remove: "removed" }[body.action] ?? body.action;
    record(words, `${tool.label}: ${schedule.id}`);
    announce(emit, body.tool);
    json(res, 200, { ok: true });
  }

  /** Change a tool schedule's time (`when`). */
  function toolSet(res, body, json, emit) {
    const { tool, schedule } = toolOf(body);
    if (!schedule) return bad(res, json, 400, "no such schedule");
    if (isRefused("tool", res, json)) return;
    if (!schedule.when) return bad(res, json, 502, `${tool.label} has no time to change`);
    const isDay = schedule.when.kind === "time_of_day";
    if (typeof body.when !== "string" || !(isDay ? HHMM : DATETIME).test(body.when)) {
      const form = isDay ? "a time as HH:MM" : "a date and time as YYYY-MM-DDTHH:MM";
      return bad(res, json, 502, `${tool.label}: give ${form}`);
    }
    schedule.when.value = body.when;
    schedule.next_run = isDay ? nextClock(body.when) : isoOf(new Date(body.when));
    record("changed", `${tool.label}: ${schedule.id}`);
    announce(emit, body.tool);
    json(res, 200, { ok: true });
  }

  const taskReply = (task, words) => ({
    ok: true,
    row: { tool: task.tool, task: task.task, state: task.state },
    messages: [words],
  });

  /** pause, resume or remove one of setup's tasks (resume on a missing one sets it up again). */
  function setupTask(res, body, json, emit) {
    const task = st.setup.find((t) => t.tool === body.tool);
    if (!task) return bad(res, json, 400, `${body.tool} has no scheduled task`);
    if (task.protected && body.action !== "resume") return bad(res, json, 400, task.protected);
    if (task.state === "missing" && body.action === "remove")
      return bad(res, json, 400, "it isn't set up");
    if (isRefused("setup", res, json)) return;
    const wasMissing = task.state === "missing";
    task.state = { pause: "off", resume: "on", remove: "missing" }[body.action];
    if (body.action === "resume" && task.when.kind === "daily")
      task.next_run = nextClock(task.when.times[0]);
    const kind = { pause: "paused", resume: "resumed", remove: "removed" }[body.action];
    record(kind, `Setup: ${task.task}`);
    announce(emit, task.tool);
    json(res, 200, taskReply(task, `${task.task}: ${wasMissing ? "set up again" : kind}`));
  }

  /** Change a setup task's time: `07:00,19:00` (daily) or `120min` (repeat). */
  function setupTaskSet(res, body, json, emit) {
    const task = st.setup.find((t) => t.tool === body.tool);
    if (!task) return bad(res, json, 400, `${body.tool} has no scheduled task`);
    if (task.protected) return bad(res, json, 400, task.protected);
    if (task.state === "missing") return bad(res, json, 400, "it isn't set up");
    if (isRefused("setup", res, json)) return;
    const when = String(body.when ?? "");
    const minutes = MINUTES_WHEN.exec(when)?.[1];
    if (task.when.kind === "interval" && minutes) {
      if (Number(minutes) < MIN_INTERVAL)
        return bad(res, json, 502, `setup: repeat every ${MIN_INTERVAL} minutes or longer`);
      task.when.minutes = Number(minutes);
      task.next_run = isoOf(new Date(Date.now() + Number(minutes) * 60_000));
    } else if (task.when.kind === "daily" && when.split(",").every((t) => HHMM.test(t))) {
      task.when.times = when.split(",");
      task.next_run = nextClock(task.when.times[0]);
    } else return bad(res, json, 502, `setup: ${task.tool} can't take "${when}" as its time`);
    record("changed", `Setup: ${task.task}`);
    announce(emit, task.tool);
    json(res, 200, taskReply(task, `${task.task}: time changed`));
  }

  /** Change a wait's words and/or trigger (an event wait takes new words only). */
  function waitEdit(res, body, json) {
    const wait = st.waits.find((w) => w.id === body.id);
    if (!wait) return bad(res, json, 502, `no wait ${body.id}`);
    if (isRefused("wait", res, json)) return;
    const item = st.items.find((i) => i.id === wait.item_id);
    if (!item) return bad(res, json, 502, "its schedule is gone");
    if (body.trigger) {
      if (item.trigger.kind !== "time") return bad(res, json, 502, EVENT_WAIT_WORDS);
      const errors = triggerErrors(body.trigger);
      if (Object.keys(errors).length) return bad(res, json, 502, Object.values(errors)[0]);
      item.trigger = body.trigger;
      item.trigger_words = describeTime(body.trigger);
      item.next_run = nextRuns(body.trigger)[0];
    }
    if (typeof body.what === "string") {
      wait.what = body.what;
      item.action.text = body.what;
    }
    record("changed", `wait: ${wait.what} (${wait.agent})`);
    json(res, 200, { ok: true, wait });
  }

  return {
    "tool-action": toolAction,
    "tool-set": toolSet,
    "setup-task": setupTask,
    "setup-task/set": setupTaskSet,
    "wait/edit": waitEdit,
  };
}
