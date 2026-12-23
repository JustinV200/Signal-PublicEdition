// The mail digest page's canned view and advanced data (mock-comms.mjs), from the mockup's
// sample: three accounts (work behind), one file to review, one announcement the hub
// couldn't speak. Scenarios (--comms): `failed` (two failed runs), `running` (the 07:00 run is
// going; after Run now it reads started from this page), `digest-down` (the view fails). `--page-state empty` is no run yet.
import { minutesAgo, todayAt } from "./comms-data.mjs";

/** The `digest-down` scenario's failed view part. */
export const DIGEST_DOWN = {
  error: "state.json couldn't be read",
  fix: "The next run starts fresh (it re-reads a few days of mail). A copy of the bad file is kept as state.json.corrupt.",
  command: "uv run --project tools/mail-digest --frozen --no-sync mail-digest --now",
};

/** The status row's words for a scenario. */
export const digestWords = (scenario, isEmpty) => {
  if (scenario === "failed") return "the last 2 runs failed";
  return isEmpty ? "set up, no run yet" : "last run worked";
};

/** The view JSON; `isStarted`: Run now was used (the view reads running). */
export function digestView(scenario, isEmpty, isStarted) {
  const isRunning = isStarted || scenario === "running";
  const hasState = !isEmpty;
  return {
    has_state: hasState,
    last_run: {
      ended_at: hasState ? todayAt(7, 3, -1) : null,
      failures: scenario === "failed" ? 2 : 0,
      cost_usd: hasState && scenario !== "failed" ? "0.42" : null,
    },
    running_since: isRunning ? minutesAgo(3) : null,
    running_from_page: Boolean(isStarted),
    accounts: hasState
      ? [
          { alias: "alt", searched_until: todayAt(7, 0, -1), behind: false },
          { alias: "personal", searched_until: todayAt(7, 0, -1), behind: false },
          { alias: "work", searched_until: todayAt(7, 1, -2), behind: true },
        ]
      : [],
    needs_review: hasState ? ["life/projects/budget/plan.md"] : [],
    pending: hasState
      ? [
          {
            sentence: "The quarterly report is due tomorrow at 1 PM",
            first_seen: todayAt(7, 2, -2),
          },
        ]
      : [],
    digest_email_at: hasState ? todayAt(7, 4, -1) : null,
    run_times: ["07:00"],
  };
}

/** The advanced JSON. */
export function digestAdvanced() {
  return {
    state_file: "tools/mail-digest/.state/state.json",
    log_file: "tools/mail-digest/.state/mail-digest.log",
    prompt_file: "tools/mail-digest/.state/prompts/mail-digest.md",
    digest_email: {
      path: "tools/mail-digest/.state/digest-email.txt",
      built_at: todayAt(7, 4, -1),
    },
    announced_keys: 38,
    checker_configured: true,
    log_tail: [
      "2026-12-14 07:03:41 INFO run: 3 accounts complete (personal 14, alt 2, work 9 messages)",
      "2026-12-14 07:03:44 INFO run done (cost 0.42 USD); summary: 'Digested 25 messages'",
    ],
  };
}
