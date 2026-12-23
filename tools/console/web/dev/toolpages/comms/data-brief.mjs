// The brief page's canned view and advanced data (mock-comms.mjs), from the mockup's sample:
// seven entries over the bookmark (1188), one open wait already seen. Scenarios (--comms):
// `away` (until Thu 17:00), `asleep`, `brief-error` (the view fails). `--page-state empty` is
// caught up. After Got it the bookmark moves to the newest entry and only open waits stay.
import { minutesAgo, todayAt } from "./comms-data.mjs";

const BOOKMARK = 1188;
/** The newest seq: where Got it moves the bookmark. */
export const LATEST = 1194;

/** The `brief-error` scenario's failed view part. */
export const BRIEF_ERROR = {
  error: "events.jsonl couldn't be read",
  fix: "The log is locked or damaged; sessions can't log to it either. Check tools/brief/.state and Check again.",
};

const entry = (seq, ref, kind, title, at, extra = {}) => ({
  seq,
  ref,
  at,
  kind,
  title,
  detail: "",
  priority: "normal",
  untrusted: false,
  source: "session",
  has_undo: false,
  ...extra,
});

const ENTRIES = [
  entry(
    1192,
    "W3",
    "waiting",
    "Approve or deny the push for M2 wave 0 (Bash: git push origin main)",
    minutesAgo(4),
    { source: "managed", priority: "high" },
  ),
  entry(1150, "W1", "waiting", "Sign work in again (mail)", todayAt(7, 2, -3), {
    source: "mail-digest",
  }),
  entry(1191, "D7", "decision", "Moved the website team meeting to Tue 13:00", minutesAgo(50), {
    detail: "Dana asked; Robin can't do Monday.",
    has_undo: true,
  }),
  entry(
    1190,
    "H5",
    "heads_up",
    "work's mail search hit its cap, so some mail wasn't read",
    todayAt(7, 3),
    { source: "mail-digest" },
  ),
  entry(1193, "N12", "new", "Texts from Mom (2 new)", minutesAgo(6), {
    untrusted: true,
    source: "rcs",
  }),
  entry(
    1189,
    "N11",
    "new",
    "3 new emails in personal: City Water, Northbank, Dana",
    todayAt(7, 3),
    {
      untrusted: true,
      source: "mail-digest",
    },
  ),
  entry(1194, "F4", "done", "Weekly review posted to life/", todayAt(21, 0, -1), {
    source: "managed",
    priority: "low",
  }),
];

/** The view JSON; `isAcked`: Got it was used (the bookmark is at the newest entry). */
export function briefView(scenario, isEmpty, isAcked) {
  const through = isAcked ? LATEST : BOOKMARK;
  const entries = isEmpty ? [] : ENTRIES.filter((e) => e.seq > through || e.kind === "waiting");
  const state = scenario === "away" || scenario === "asleep" ? scenario : "here";
  return {
    you: {
      state,
      ends_at: state === "away" ? todayAt(17, 0, 3) : null,
      note: state === "away" ? "at the cabin" : "",
      end_given: state === "away",
    },
    through,
    latest_seq: entries.reduce((max, e) => Math.max(max, e.seq), 0),
    entries,
    // The count and the stale list follow the items: no wait here is old enough to be stale.
    needs_you: entries.filter((e) => e.kind === "waiting").length,
    stale: [],
    stale_count: 0,
    stale_after_days: 14,
  };
}

/** The advanced JSON. */
export function briefAdvanced(isAcked) {
  return {
    log_path: "tools/brief/.state/events.jsonl",
    log_lines: 212,
    entries: 38,
    compacted_at: todayAt(3, 0, -2),
    bookmark: isAcked ? LATEST : BOOKMARK,
    deliveries: {
      kept: 50,
      last: { surface: "session", at: minutesAgo(80), acked_at: minutesAgo(78) },
    },
    hook_log: "tools/brief/.state/hook.log",
    hook_tail: [
      "2026-12-14 14:01:12 session 0c7e4b1a: present, full brief due, injected 4 refs (1,812 chars)",
    ],
    away: { state: "here", ends_at: null, end_given: false, since_seq: 0 },
  };
}
