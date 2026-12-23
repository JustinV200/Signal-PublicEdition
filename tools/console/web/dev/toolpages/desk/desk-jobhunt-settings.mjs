// Canned run settings for the mock's job hunt page (mock-jobhunt-settings.mjs): the `jobhunt show
// --json` object, built from an in-memory state. The words and the next run are worked out here
// the way the real CLI does, simply. Scenarios (--desk-jobhunt): settings-every, settings-paused,
// settings-close (two runs under 3 hours apart), settings-differs (the scheduled job has other
// times), settings-unavailable, settings-config-error,
// settings-unreadable (2 notes lines skipped), settings-error (the read fails) and
// settings-refuse (every save is refused); no-task and task-off show in the next-run line; empty
// has no notes.
const DIFFERS =
  "Jobs really run every day at 8:00 AM, 1:00 PM and 7:00 PM. This page's settings say every day at 9:00 AM, 2:00 PM and 8:00 PM. Saving new times or days here changes the real ones.";
const MS_PER_DAY = 86_400_000;
export const WEEK = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const LIMITS = {
  per_run: [1, 10],
  search_rounds: [1, 5],
  max_times: 6,
  every_hours: [2, 3, 4, 6, 8, 12],
  max_chips: 10,
  chip_chars: 60,
  note_chars: 500,
  max_notes: 30,
  max_sources: 10,
  source_chars: 200,
  max_words: 30,
  max_searches: 10,
  days: WEEK,
};
const LEVELS = [
  { value: "internship", label: "Internship or placement" },
  { value: "new_grad", label: "New graduate or entry level" },
  { value: "mid", label: "Mid level" },
  { value: "senior", label: "Senior" },
  { value: "any", label: "Any level" },
];
const SOURCES = [
  {
    id: "web-search",
    description: "The agent searches the web for your roles and places; any field, any country.",
  },
  {
    id: "company-boards",
    description:
      "A scan of the job boards of the companies in boards.csv; the starter list (off unless your runbook turns it on) is mostly US tech companies.",
  },
  {
    id: "tech-sites",
    description: "Built In, Hacker News and Y Combinator; mostly US software jobs.",
  },
  { id: "runbook", description: "The sources you wrote into your own runbook's Discover section." },
];
const MODELS = [
  {
    value: "sonnet",
    label: "sonnet (recommended)",
    reason: "Form filling and tailoring; Opus isn't worth the cost.",
    disabled_reason: null,
  },
  { value: "opus", label: "opus", reason: null, disabled_reason: null },
  { value: "haiku", label: "haiku", reason: null, disabled_reason: null },
  { value: "fable", label: "fable", reason: null, disabled_reason: null },
];
const local = (d, time) => {
  const [h, m] = time.split(":").map(Number);
  const at = new Date(d);
  at.setHours(h, m, 0, 0);
  return at;
};
const clock = (time) => {
  const [h, m] = time.split(":").map(Number);
  return `${h % 12 || 12}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
};
const list = (items) =>
  items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items.at(-1)}`;
const dayName = (d) => d[0].toUpperCase() + d.slice(1);

/** The seeded notes: plain, with a file, multi-line and with markup (shown as text). */
function seedNotes(scenario) {
  if (scenario === "empty" || scenario === "settings-unreadable") return [];
  return [
    {
      id: "n-1a2b3c4d",
      at: "2026-12-15T14:03:05",
      text: "focus on Exampleton web roles this week",
      file: null,
    },
    {
      id: "n-5e6f7a8b",
      at: "2026-12-14T09:12:41",
      text: "updated resume attached",
      file: "2026-12-14-resume.pdf",
    },
    {
      id: "n-9c0d1e2f",
      at: "2026-12-13T18:30:00",
      text: "skip anything that needs a clearance\n<b>not bold</b> <img src=x onerror=alert(1)>",
      file: null,
    },
  ];
}

/** The in-memory state a scenario starts from. */
export function seedState(scenario) {
  const settings = {
    schedule: {
      mode: "times",
      times: ["09:00", "14:00", "20:00"],
      days: [...WEEK],
      every_hours: 3,
      start: "09:00",
      end: "21:00",
    },
    pause: { paused: false, until: null },
    run: {
      per_run: 5,
      search_rounds: 2,
      model: "opus",
      locations: ["Paris", "Remote"],
      roles: ["web developer", "data analyst", "support engineer", "junior software engineer"],
      field: "web development",
      level: "new_grad",
      sources: ["web-search", "jobs.example.org"],
    },
    scan: { title_words: [], exclude_words: [], searches: [] },
  };
  // A first run: nothing about the work is set yet.
  if (scenario === "empty") {
    Object.assign(settings.run, { locations: [], roles: [], field: "", level: "", sources: [] });
  }
  if (scenario === "settings-every") {
    Object.assign(settings.schedule, { mode: "every", days: WEEK.slice(0, 5) });
  }
  if (scenario === "settings-paused") {
    const until = new Date(Date.now() + 5 * MS_PER_DAY).toLocaleDateString("en-CA");
    settings.pause = { paused: true, until };
  }
  if (scenario === "settings-close") settings.schedule.times = ["09:00", "10:30", "20:00"];
  return { settings, notes: seedNotes(scenario), nextNote: 1 };
}

const planned = (s) => {
  if (s.mode === "times") return [...s.times].sort();
  const out = [];
  for (let at = Number(s.start.slice(0, 2)); at <= Number(s.end.slice(0, 2)); at += s.every_hours) {
    out.push(`${String(at).padStart(2, "0")}:${s.start.slice(3)}`);
  }
  return out;
};

function scheduleWords(s) {
  const days =
    s.days.length === 7
      ? "Every day"
      : s.days.join() === "mon,tue,wed,thu,fri"
        ? "Weekdays"
        : list(s.days.map(dayName));
  if (s.mode === "every") {
    return `Every ${s.every_hours} hours from ${clock(s.start)} to ${clock(s.end)}, ${days.toLowerCase()}`;
  }
  return `${days} at ${list(planned(s).map(clock))}`;
}

function gapWarnings(s) {
  const mins = planned(s).map((t) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3)));
  const tight = mins.some((m, i) => i > 0 && m - mins[i - 1] < 180);
  return tight
    ? ["Some runs are under 3 hours apart: a run still going makes the next one skip."]
    : [];
}

/** The next planned run after `now` (a Date), or null when paused or none in 8 days. */
function nextRun(settings, now) {
  if (settings.pause.paused) return null;
  const from = settings.pause.until ? local(`${settings.pause.until}T00:00`, "00:00") : now;
  for (let back = 0; back < 8; back += 1) {
    const day = new Date(from.getTime() + back * MS_PER_DAY);
    if (!settings.schedule.days.includes(WEEK[(day.getDay() + 6) % 7])) continue;
    const hit = planned(settings.schedule)
      .map((t) => local(day, t))
      .find((at) => at > from);
    if (hit) return hit;
  }
  return null;
}

function missingNames(run) {
  const needed = [
    ["field", run.field],
    ["experience level", run.level],
    ["job sources", run.sources.length],
    ["places", run.locations.length],
    ["roles", run.roles.length],
  ];
  return needed.filter(([, value]) => !value).map(([name]) => name);
}

/** The `show --json` object for `state` under `scenario`. */
export function showJson(state, scenario) {
  const { settings } = state;
  const task = { "no-task": "missing", "task-off": "off" }[scenario] ?? "on";
  const until = settings.pause.until;
  const pauseWords = settings.pause.paused
    ? until
      ? `Paused until ${new Date(`${until}T12:00`).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" })}`
      : "Paused"
    : null;
  const next = task === "on" ? nextRun(settings, new Date()) : null;
  return {
    settings,
    limits: LIMITS,
    models: MODELS,
    levels: LEVELS,
    sources: SOURCES,
    missing: missingNames(settings.run),
    words: {
      schedule: scheduleWords(settings.schedule),
      pause: pauseWords,
      warnings: [
        ...(scenario === "settings-differs" ? [DIFFERS] : []),
        ...gapWarnings(settings.schedule),
      ],
    },
    next_run: next ? next.toISOString() : null,
    task,
    notes: state.notes, // newest first
    notes_unreadable: scenario === "settings-unreadable" ? 2 : 0,
    config_error:
      scenario === "settings-config-error" ? "config.toml: [run] per_run must be 1 to 10" : null,
  };
}
