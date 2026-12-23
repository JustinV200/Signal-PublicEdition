// What each Scheduler row can do and why not, for the mock's view (the shapes console
// `_rows/capabilities.py` serves: can_remove, can_edit, can_restore, is_protected, why_not, when,
// options, remove_impact). Pure: rows in, keys out.
const NO_WHY = { pause: null, run: null, remove: null, edit: null };
const MISSING_WORDS = "it isn't set up; Set up again adds it back";

/** u13a's words for a wait that waits for an event: its words change, its trigger doesn't. */
export const EVENT_WAIT_WORDS =
  "you can change its words, but not its trigger: it waits for an event";

/** A scheduler item: everything is on. */
export const schedulerCaps = () => ({ can_remove: true, can_edit: true, why_not: { ...NO_WHY } });

/** An agent wait: Cancel always; Edit while it is open (an event wait takes new words only). */
export function waitCaps({ isEnded, isGone, isEvent }) {
  const edit = isGone
    ? "its schedule is gone"
    : isEnded
      ? "it has fired or ended; ask the agent to wait again"
      : isEvent
        ? EVENT_WAIT_WORDS
        : null;
  return { can_remove: true, can_edit: !(isGone || isEnded), why_not: { ...NO_WHY, edit } };
}

/** A contract tool's schedule: its own flags and words, with a stock reason for a flag left off. */
export function toolCaps(schedule, label) {
  const why = (key, on) => (on ? null : (schedule.why_not?.[key] ?? `${label} doesn't offer this`));
  return {
    can_pause: schedule.can_pause,
    can_run_now: schedule.can_run_now,
    can_remove: schedule.can_remove,
    can_edit: schedule.can_edit,
    why_not: {
      pause: why("pause", schedule.can_pause),
      run: why("run", schedule.can_run_now),
      remove: why("remove", schedule.can_remove),
      edit: why("edit", schedule.can_edit),
    },
    when: schedule.when,
    options: schedule.options,
  };
}

/** A setup task: Pause and Remove unless protected, Set up again when missing, Edit for times. */
export function setupCaps(task, platform) {
  const isMissing = task.state === "missing";
  const isProtected = Boolean(task.protected);
  const place = platform === "linux" ? "its systemd timer" : "Task Scheduler";
  const editWords = {
    logon: "it starts at login, so there's no time to change",
    other: `its trigger is one this page can't change; change it in ${place}`,
  }[task.when.kind];
  const canEdit = !isMissing && ["daily", "interval"].includes(task.when.kind);
  const blocked = isMissing ? MISSING_WORDS : task.protected;
  const canAct = !isMissing && !isProtected;
  return {
    can_pause: canAct,
    can_remove: canAct,
    can_edit: canEdit,
    can_restore: isMissing,
    is_protected: isProtected,
    why_not: {
      pause: canAct ? null : blocked,
      run: null,
      remove: canAct ? null : blocked,
      edit: canEdit ? null : isMissing ? MISSING_WORDS : (editWords ?? null),
    },
    when: task.when,
    remove_impact: canAct ? task.impact : null,
  };
}
