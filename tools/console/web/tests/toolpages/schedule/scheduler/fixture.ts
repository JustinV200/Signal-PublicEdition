// Shared test rows for the Scheduler page's pure-word and row tests, and a fixed `now`
// (Tue 15 Dec 2026, 14:05, this machine's zone) so the time words read the same everywhere.
import type {
  ScheduleRow,
  SchedulerItem,
} from "../../../../src/toolpages/schedule/scheduler/data/types";

export const NOW = new Date(2026, 11, 15, 14, 5);

/** An ISO time `days` from NOW's day at `hour:minute` (this zone). */
export const at = (days: number, hour: number, minute = 0): string =>
  new Date(2026, 11, 15 + days, hour, minute).toISOString();

export const ITEM: SchedulerItem = {
  id: "s-1a2b3c4d",
  name: "Morning brief",
  owner: "owner",
  createdBy: "main",
  paused: false,
  trigger: {},
  action: { kind: "prompt_main" },
  conditions: {},
  limits: {},
  cooldownMinutes: 0,
};

/** A scheduled Scheduler row; `extra` overrides any field. */
export function makeRow(extra: Partial<ScheduleRow> = {}): ScheduleRow {
  return {
    kind: "row",
    key: "scheduler:s-1a2b3c4d",
    source: "scheduler",
    sourceLabel: "Scheduler",
    id: "s-1a2b3c4d",
    itemId: "s-1a2b3c4d",
    agent: null,
    tool: null,
    toolName: "",
    name: "Morning brief",
    triggerWords: "Weekdays at 8:00 AM",
    checkedWords: null,
    nextRun: at(1, 8),
    since: null,
    lastRun: { at: at(0, 8), result: "ran", reason: "sent to Main", link: null },
    state: "scheduled",
    endedWords: null,
    canPause: true,
    canRunNow: true,
    isLogon: false,
    canRemove: true,
    canEdit: true,
    canRestore: false,
    isProtected: false,
    whyNot: NO_WHY,
    when: null,
    options: [],
    removeImpact: null,
    changedOutside: null,
    item: ITEM,
    ...extra,
  };
}

const NO_WHY = { pause: null, run: null, remove: null, edit: null };
const base = (extra: Partial<ScheduleRow>) => makeRow({ item: null, itemId: null, ...extra });

/** v2 rows of every other source, as u13a's server words them. */
export const V2_ROWS = {
  waitTime: base({
    source: "agent",
    key: "wait:w-1",
    id: "w-1",
    agent: "mgr-jobs",
    item: {
      ...ITEM,
      id: "s-w1",
      trigger: { kind: "time", schedule: "daily", time: "09:00" },
      action: { kind: "message_agent", agent: "mgr-jobs", text: "check the board" },
    },
    itemId: "s-w1",
  }),
  waitEvent: base({
    source: "agent",
    key: "wait:w-2",
    id: "w-2",
    agent: "mgr-jobs",
    whyNot: {
      ...NO_WHY,
      edit: "you can change its words, but not its trigger: it waits for an event",
    },
    item: {
      ...ITEM,
      id: "s-w2",
      trigger: { kind: "mail", account: "personal", query: "offer" },
      action: { kind: "message_agent", agent: "mgr-jobs", text: "the offer mail" },
    },
    itemId: "s-w2",
  }),
  waitEnded: base({
    source: "agent",
    key: "wait:w-3",
    id: "w-3",
    state: "ended",
    canEdit: false,
    whyNot: { ...NO_WHY, edit: "it has fired or ended; ask the agent to wait again" },
  }),
  toolDay: base({
    source: "tool",
    key: "tool:trading-desk:open",
    tool: "trading-desk",
    sourceLabel: "Trading desk",
    id: "open",
    canRunNow: true,
    canPause: true,
    canRemove: false,
    whyNot: { ...NO_WHY, remove: "the desk's open timer is built in" },
    when: { kind: "time_of_day", value: "09:30", tz: "America/New_York" },
  }),
  toolV1: base({
    source: "tool",
    key: "tool:old:tick",
    tool: "old",
    sourceLabel: "Old",
    id: "tick",
    canRunNow: true,
    canPause: false,
    canRemove: false,
    canEdit: false,
    whyNot: {
      pause: "Old doesn't offer this yet",
      run: null,
      remove: "Old doesn't offer this yet",
      edit: "Old doesn't offer this yet",
    },
  }),
  toolDatetime: base({
    source: "tool",
    key: "tool:sleepmode:wake",
    tool: "sleepmode",
    sourceLabel: "Sleep mode",
    id: "wake",
    canPause: false,
    whyNot: { ...NO_WHY, pause: "a wake can't be paused; remove it instead" },
    when: { kind: "datetime", value: "2026-12-16T07:00", tz: null },
  }),
  setupDaily: base({
    source: "setup",
    key: "setup:jobhunt",
    tool: "jobhunt",
    sourceLabel: "Setup",
    id: "jobhunt",
    state: "on",
    when: { kind: "daily", times: ["07:00", "12:00", "19:00"] },
    removeImpact: "Job hunt stops looking for new postings.",
  }),
  setupInterval: base({
    source: "setup",
    key: "setup:calendar",
    tool: "calendar",
    id: "calendar",
    state: "on",
    when: { kind: "interval", minutes: 120 },
  }),
  setupLogon: base({
    source: "setup",
    key: "setup:trading-desk",
    tool: "trading-desk",
    id: "trading-desk",
    state: "paused",
    isLogon: true,
    canEdit: false,
    whyNot: { ...NO_WHY, edit: "it starts at login, so there's no time to change" },
    when: { kind: "logon" },
  }),
  setupProtected: base({
    source: "setup",
    key: "setup:console",
    tool: "console",
    id: "console",
    state: "on",
    isProtected: true,
    canPause: false,
    canRemove: false,
    whyNot: { ...NO_WHY, pause: "the console must stay on", remove: "the console must stay on" },
    when: { kind: "daily", times: ["06:00"] },
  }),
  setupMissing: base({
    source: "setup",
    key: "setup:whiteboard",
    tool: "whiteboard",
    id: "whiteboard",
    state: "missing",
    canRestore: true,
    canPause: false,
    canRemove: false,
    canEdit: false,
    whyNot: {
      pause: "it isn't set up; Set up again adds it back",
      run: null,
      remove: "it isn't set up; Set up again adds it back",
      edit: "it isn't set up; Set up again adds it back",
    },
  }),
} satisfies Record<string, ScheduleRow>;
