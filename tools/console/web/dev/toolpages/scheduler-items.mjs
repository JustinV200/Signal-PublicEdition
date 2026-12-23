// Canned data for the Scheduler page's mock (mock-scheduler.mjs): the scheduler's items as
// `list --json` prints them (with the added trigger words, checked, next run, last run and ended
// fields) and the sessions daemon's waits. Times are relative to now (`at`), so the sample reads
// the same every day. The mockup's sample (index.html:595-700) translated; the hostile-name
// item checks that nothing renders as HTML. The history per item is in scheduler-history.mjs.
import { at, localIso } from "./scheduler-time.mjs";

export const MAIN = { kind: "agent", id: "main-0001", name: "Main" };
const sundayIn = (7 - new Date().getDay()) % 7 || 7;
const DAY_NAMES = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTH_NAMES = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];
/** `Once on Sun 20 Dec 2026, 8:00 AM` for the day `days` from today (worked out, never typed). */
const onceWords = (days, clock) => {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return `Once on ${DAY_NAMES[d.getDay()]} ${d.getDate()} ${MONTH_NAMES[d.getMonth()]} ${d.getFullYear()}, ${clock}`;
};

// ---- Items: [item, words, checked, next_run, last_run, ended] ----
const item = (id, name, trigger, action, extra = {}) => ({
  id,
  name,
  trigger,
  action,
  conditions: {},
  limits: {},
  cooldown_minutes: 0,
  owner: "owner",
  created_by: "main",
  paused: false,
  ...extra,
});
const polled = (minutes) => ({ method: "poll", minutes });

/** The scheduler's items as `list --json` would print them, with the added fields. */
export function seedItems() {
  const weekdays = {
    kind: "time",
    schedule: "weekly",
    days: ["mon", "tue", "wed", "thu", "fri"],
    time: "08:00",
  };
  const prWait = { kind: "github", repo: "octocat/hello-world", pr: 42, every_minutes: 5 };
  return [
    {
      ...item("s-1a2b3c4d", "Morning brief", weekdays, { kind: "prompt_main", prompt: "brief me" }),
      trigger_words: "Weekdays at 8:00 AM",
      checked: null,
      next_run: at(1, 8),
      ended: null,
      last_run: { at: at(0, 8), result: "ran", reason: "sent to Main", link: MAIN },
    },
    {
      ...item(
        "s-9f8e7d6c",
        "Digest run",
        { kind: "time", schedule: "daily", time: "07:00" },
        { kind: "tool_command", command: "mail-digest-run" },
        { created_by: "page" },
      ),
      trigger_words: "Every day at 7:00 AM",
      checked: null,
      next_run: at(1, 7),
      ended: null,
      last_run: { at: at(0, 7), result: "ran", reason: "mail-digest run: digest sent (2 mails)" },
    },
    {
      ...item(
        "s-5544aabb",
        "Watch for invoices",
        { kind: "mail", account: "personal", query: "from:landlord invoice", every_minutes: 10 },
        {
          kind: "notify",
          channels: ["phone", "brief"],
          text: "New invoice mail from the landlord",
          hand_to_main: true,
        },
        { created_by: "page" },
      ),
      trigger_words: 'New mail in personal matching "from:landlord invoice"',
      checked: polled(10),
      next_run: null,
      ended: null,
      last_run: {
        at: at(-1, 9, 12),
        result: "ran",
        reason: "phone: sent · brief: logged",
        link: { kind: "brief", id: "b-4411", name: null },
      },
    },
    {
      ...item(
        "s-77aa00ff",
        "Weekly review manager",
        { kind: "time", schedule: "weekly", days: ["sun"], time: "18:00" },
        {
          kind: "start_manager",
          prompt: "Review the week",
          repo: "C:\\code\\Signal",
          model: "opus",
        },
      ),
      trigger_words: "Sundays at 6:00 PM",
      checked: null,
      next_run: at(sundayIn, 18),
      ended: null,
      last_run: {
        at: at(-2, 18),
        result: "skipped",
        reason: "near the usage limit: 5-hour window at 92%",
      },
    },
    {
      ...item(
        "s-c0ffee01",
        "Rent reminder",
        { kind: "time", schedule: "once", at: at(5, 8).slice(0, 16) },
        { kind: "prompt_main", prompt: "remind me the rent is due" },
      ),
      trigger_words: onceWords(5, "8:00 AM"),
      checked: null,
      next_run: at(5, 8),
      ended: null,
      last_run: null,
    },
    {
      ...item(
        "s-0badf00d",
        "Standup ping",
        { kind: "time", schedule: "every", minutes: 30 },
        { kind: "run_skill", name: "review", args: "" },
        { created_by: "page", paused: true },
      ),
      trigger_words: "Every 30 minutes",
      checked: null,
      next_run: null,
      ended: null,
      last_run: {
        at: at(-1, 17, 30),
        result: "ran",
        reason: "sent to Main with the review skill bound",
        link: MAIN,
      },
    },
    {
      ...item(
        "s-e11d0004",
        "Sunday cleanup",
        { kind: "time", schedule: "weekly", days: ["sun"], time: "10:00" },
        { kind: "tool_command", command: "whiteboard-todo-sync" },
        { limits: { max_runs: 4 } },
      ),
      trigger_words: "Sundays at 10:00 AM",
      checked: null,
      next_run: null,
      ended: "it has already run its 4 times",
      last_run: { at: at(-2, 10), result: "skipped", reason: "it has already run its 4 times" },
    },
    {
      ...item(
        "s-ab12cd34",
        "",
        { kind: "github", repo: "octocat/hello-world", pr: 118, every_minutes: 5 },
        { kind: "prompt_main", prompt: "PR 118 merged: tell me what changed" },
        { owner: "main" },
      ),
      trigger_words: "PR #118 in octocat/hello-world changes state",
      checked: polled(5),
      next_run: null,
      ended: null,
      last_run: {
        at: at(-1, 16, 20),
        result: "failed",
        reason: "gh exited 1: HTTP 502 from api.github.com",
      },
    },
    {
      ...item(
        "s-c4a1n001",
        "Digest after brief",
        { kind: "item_done", item: "s-1a2b3c4d", when: "finishes" },
        { kind: "prompt_main", prompt: "now the digest" },
      ),
      trigger_words: 'When "Morning brief" finishes',
      checked: { method: "subscribe" },
      next_run: null,
      ended: null,
      last_run: null,
    },
    {
      ...item(
        "s-badc0de1",
        "<img src=x onerror=alert(1)>",
        { kind: "time", schedule: "daily", time: "21:30" },
        { kind: "prompt_main", prompt: "x" },
      ),
      trigger_words: "Every day at 9:30 PM",
      checked: null,
      next_run: at(0, 21, 30),
      ended: null,
      last_run: { at: at(-1, 21, 30), result: "failed", reason: "<b>not bold</b>" },
    },
    {
      ...item(
        "s-ae1b0001",
        "",
        prWait,
        { kind: "message_agent", agent: "mgr-jobs", text: "PR #42 merges" },
        { owner: "agent:mgr-jobs", created_by: "agent:mgr-jobs" },
      ),
      trigger_words: "PR #42 in octocat/hello-world changes state",
      checked: polled(5),
      next_run: null,
      ended: null,
      last_run: null,
    },
    {
      ...item(
        "s-ae1b0002",
        "",
        { kind: "time", schedule: "once", at: at(0, 23, 50).slice(0, 16) },
        {
          kind: "message_agent",
          agent: "main-0001",
          text: "an hour passes, then check the digest",
        },
        { owner: "agent:main-0001", created_by: "agent:main-0001" },
      ),
      trigger_words: "Once today at 11:50 PM",
      checked: null,
      next_run: at(0, 23, 50),
      ended: null,
      last_run: null,
    },
  ];
}

/** The sessions daemon's `list_waits` rows, times already local ISO. */
export function seedWaits() {
  return [
    {
      id: "w-0a1b2c3d",
      agent: "mgr-jobs",
      what: "PR #42 merges",
      since: localIso(at(0, 13, 40)),
      next_check: localIso(at(0, 23, 5)),
      item_id: "s-ae1b0001",
    },
    {
      id: "w-1b2c3d4e",
      agent: "main-0001",
      what: "an hour passes, then check the digest",
      since: localIso(at(0, 13, 55)),
      next_check: localIso(at(0, 23, 50)),
      item_id: "s-ae1b0002",
    },
    {
      // Its item is gone: an ended row with only Cancel.
      id: "w-2c3d4e5f",
      agent: "mgr-jobs",
      what: "the nightly build finishes",
      since: localIso(at(-1, 22)),
      next_check: null,
      item_id: "s-gone0001",
    },
  ];
}
