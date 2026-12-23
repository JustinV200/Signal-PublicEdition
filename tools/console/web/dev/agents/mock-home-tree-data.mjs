// The managers of the mock's Home tree (`--home-tree mixed|crowded|none-inactive`): every
// state Home's tree can show, with what a close check finds for each. Used only by
// mock-home-tree.mjs. Times are the daemon's local `YYYY-MM-DD HH:MM:SS`, relative to now so
// `today` and `yesterday` read right whenever the mock runs.

const pad = (n) => String(n).padStart(2, "0");

/** The daemon's local-time string for `daysAgo` days back at `hour:minute`. */
function localAt(daysAgo, hour, minute) {
  const d = new Date();
  d.setDate(d.getDate() - daysAgo);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(hour)}:${pad(minute)}:00`;
}

const SUBAGENT = (id, state, progress) => ({
  id,
  kind: "implementer",
  description: progress,
  state,
  progress,
  steps: [],
});

/**
 * One manager as the mock keeps it. `recency` orders the unpinned group (bigger is newer),
 * `pinSeq` the Pinned group (null: not pinned); both are plain counters.
 */
function manager(id, name, recency, fields = {}) {
  return {
    id,
    role: "manager",
    name,
    parent: "main-0001",
    repo: "Signal",
    state: "idle",
    is_live: true,
    cost_usd: 0.4,
    model: "sonnet",
    ctx_pct: 30,
    current_task: "",
    branch: `mgr/${id}`,
    error: null,
    queued_count: 0,
    subagents: [],
    activity: "active",
    idle_since: null,
    unread: 0,
    room_mark: null,
    needs_owner_at: null,
    recency,
    pinSeq: null,
    check: {
      subagentsRunning: 0,
      waits: 0,
      hasWorktree: true,
      uncommitted: false,
      unlandedCommits: 0,
    },
    ...fields,
  };
}

const inactive = (since) => ({ activity: "inactive", idle_since: since });

// One room mark of each kind. The room is the rooms mock's Website project.
const marked = (cause, via = null) => ({
  room_mark: { room: "7f3a".repeat(16), cause, via, at: localAt(0, 14, 2) },
});

/** The `mixed` set: two pinned, an active idle one with a wait due soon, an error, two inactive. */
function mixed() {
  return [
    manager("mgr-jobs", "Job applications", 50, {
      state: "working",
      cost_usd: 0.87,
      ctx_pct: 58,
      current_task: "Follow up on the data analyst role",
      progress_pct: 40,
      pinSeq: 1,
      ...marked("room_text"),
      subagents: [SUBAGENT("sub-live", "running", "Reading the posting's page")],
      check: {
        subagentsRunning: 1,
        waits: 0,
        hasWorktree: true,
        uncommitted: true,
        unlandedCommits: 1,
      },
    }),
    manager("mgr-brief", "Brief tidy", 10, {
      ...inactive(localAt(0, 8, 31)),
      pinSeq: 2,
      unread: 1,
    }),
    manager("mgr-digest", "Digest template", 40, {
      unread: 2,
      current_task: "Waiting for PR #42 to merge",
      ...marked("agent", "mgr-jobs"),
      check: {
        subagentsRunning: 0,
        waits: 1,
        hasWorktree: true,
        uncommitted: false,
        unlandedCommits: 0,
      },
    }),
    manager("mgr-fail", "Scheduler cleanup", 30, {
      state: "error",
      error: "the CLI exited with code 2",
      ...marked("unknown_history"),
    }),
    manager("mgr-weekly", "Weekly plan", 20, {
      ...inactive(localAt(0, 9, 12)),
      // A cause this page doesn't know.
      ...marked("something_new"),
      subagents: [SUBAGENT("sub-done", "done", "found two minors")],
    }),
    manager("mgr-old", "Old cleanup", 5, {
      ...inactive(localAt(1, 16, 40)),
      state: "stopped",
      // As an older daemon sends it: no `room_mark` key at all.
      room_mark: undefined,
      check: {
        subagentsRunning: 0,
        waits: 0,
        hasWorktree: true,
        uncommitted: true,
        unlandedCommits: 2,
      },
    }),
  ];
}

/**
 * The managers for a scenario, in no particular order (the mock sorts them).
 * @param {string} scenario `mixed`, `crowded` (+8 inactive) or `none-inactive`.
 */
export function scenarioManagers(scenario) {
  const base = mixed();
  if (scenario === "none-inactive") return base.filter((node) => node.activity !== "inactive");
  if (scenario !== "crowded") return base;
  const extra = Array.from({ length: 8 }, (_, i) =>
    manager(
      `mgr-old-${i + 1}`,
      `Finished job ${i + 1}`,
      4 - i * 0.1,
      inactive(localAt(i + 2, 10, 5)),
    ),
  );
  return [...base, ...extra];
}
