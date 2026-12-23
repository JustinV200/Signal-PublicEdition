// Canned trading desk data for the mock (mock-desk.mjs): the three sample books of the design
// (swing trading with three positions, income paused with a cycle error, core LIVE and
// halted), the config-only reply for a stopped daemon, stats rows and the four file facts.
// Positions may carry the reasoning keys: decider (AAPL), summarised with a long token (NVDA),
// none (SPY) and an older row with only a rationale (VTI).
const MS_PER_MINUTE = 60_000;
const iso = (ms) => new Date(ms).toISOString();

const position = (symbol, qty, entry, now, pl, stop, target, usageOut, reasoning = {}) => ({
  symbol,
  side: "long",
  qty,
  entry,
  now,
  unrealized_pl: pl,
  stop,
  target,
  usage_out: usageOut,
  ...reasoning,
});

const AAPL_REASONING = {
  reason_line:
    "Catalyst: Q3 beat + raised guidance (10-27) · Why: momentum after earnings, entry below the 20-day high",
  catalyst: "Q3 beat + raised guidance (10-27)",
  why: "momentum after earnings, entry below the 20-day high",
  risks: "A market-wide selloff, or a close back under the gap fill, would prove it wrong.",
  exit_plan: "Take half off near 195 if volume fades.",
  sizing: "starter: a third of full size until the trend confirms",
  rationale:
    "Earnings beat and guidance rose. Buyers held the gap. The stop sits below the gap fill.",
  priced_in: "Part of the beat was expected; the guidance raise was not.",
  review_note: "Stop below the gap fill is sensible; size fits the book.",
  reasoning_by: "decider",
  horizon: "2 weeks",
  expected_gain_pct: 4.6,
  probability: 0.62,
  trade_source: "news",
};

const NVDA_REASONING = {
  reason_line: "Catalyst: product event · Why: supply news points to higher demand",
  catalyst: "product event",
  why: "supply news points to higher demand",
  risks: `Export limits.${"x".repeat(90)}`,
  exit_plan: "Cut if it loses the 50-day line.",
  sizing: "half size, the book's usual",
  rationale: "Supply chain reports suggest orders are up.",
  priced_in: "",
  review_note: "",
  reasoning_by: "summarised",
  horizon: "1 month",
  expected_gain_pct: 8,
  probability: 0.55,
  trade_source: "big_move",
};

const VTI_REASONING = {
  reason_line: "Why: broad market core holding",
  catalyst: "",
  why: "",
  risks: "",
  exit_plan: "",
  sizing: "",
  rationale: "broad market core holding",
  priced_in: "",
  review_note: "",
  reasoning_by: "",
  horizon: "",
  expected_gain_pct: 6,
  probability: 0.6,
  trade_source: "unknown",
};

/** The books as the daemon serves them; the mock flips `paused` in place. */
export function startBooks() {
  const cycle = iso(Date.now() - 4 * MS_PER_MINUTE);
  return [
    {
      name: "swing",
      mode: "PAPER",
      preset: "balanced",
      paused: false,
      halted: false,
      last_cycle: cycle,
      last_trigger: "news",
      last_error: null,
      equity: "10312.40",
      day_open_equity: "10000.00",
      pnl: "312.40",
      pnl_pct: "3.12",
      buying_power: "24110.00",
      positions: [
        position(
          "AAPL",
          "10",
          "189.20",
          "191.05",
          "18.50",
          "185.00",
          "198.00",
          "hold",
          AAPL_REASONING,
        ),
        position(
          "NVDA",
          "4",
          "412.10",
          "405.30",
          "-27.20",
          "398.00",
          "440.00",
          "exit",
          NVDA_REASONING,
        ),
        position("SPY", "2", "502.00", "503.10", "2.20", null, null, null),
      ],
    },
    {
      name: "income",
      mode: "PAPER",
      preset: "conservative",
      paused: true,
      halted: false,
      last_cycle: cycle,
      last_trigger: "big_move",
      last_error: "cycle failed: Alpaca didn't answer in 30 s",
      equity: "5050.00",
      day_open_equity: "5102.00",
      pnl: "-52.00",
      pnl_pct: "-1.02",
      buying_power: "10100.00",
      positions: [],
    },
    {
      name: "core",
      mode: "LIVE",
      preset: "steady",
      paused: false,
      halted: true,
      last_cycle: cycle,
      last_trigger: null,
      last_error: null,
      equity: "19800.00",
      day_open_equity: "19800.00",
      pnl: "0.00",
      pnl_pct: "0.00",
      buying_power: "0.00",
      positions: [
        position(
          "VTI",
          "30",
          "240.00",
          "238.00",
          "-60.00",
          "230.00",
          "260.00",
          "hold",
          VTI_REASONING,
        ),
      ],
    },
  ];
}

const CONFIG_BOOKS = [
  { name: "swing", mode: "PAPER", preset: "balanced", pot: "10000.00", set_aside: "2000.00" },
  { name: "income", mode: "PAPER", preset: "conservative", pot: "5000.00", set_aside: "0.00" },
  { name: "core", mode: "LIVE", preset: "steady", pot: "20000.00", set_aside: "5000.00" },
];

const CHECKS = {
  up: { words: "running, 3 books", fix: null, command: null, daemon: "up" },
  empty: { words: "running, 0 books", fix: null, command: null, daemon: "up" },
  down: {
    words: "installed, 3 books, daemon not running",
    fix: "Start the daemon, then check again.",
    command: "uv run --project tools/trading-desk --frozen --no-sync trading-desk run",
    daemon: "down",
  },
};

/** The `view` part for `scenario`, or null for a config error (the caller fails the part). */
export function tradingView(scenario, books) {
  if (scenario === "config-error") return null;
  if (scenario === "down") {
    return {
      check: CHECKS.down,
      source: "config",
      usage_out: false,
      stale_sources: [],
      daemon_error: null,
      books: CONFIG_BOOKS,
    };
  }
  return {
    check: scenario === "empty" ? CHECKS.empty : CHECKS.up,
    source: "daemon",
    usage_out: scenario === "usage-out",
    stale_sources: scenario === "empty" ? [] : ["news"],
    daemon_error: null,
    books: scenario === "empty" ? [] : books,
  };
}

/** The `advanced` part. */
export function tradingAdvanced() {
  const hour = 60 * MS_PER_MINUTE;
  const row = (book, source, open, closed, scored, wins, pnlCents) => ({
    book,
    source,
    open,
    closed,
    scored,
    wins,
    pnl_cents: pnlCents,
  });
  return {
    stats: {
      rows: [
        row("swing", "news", 1, 3, 2, 1, 200),
        row("swing", "big_move", 2, 1, 1, 0, -450),
        row("income", "news", 0, 2, 0, 0, 0),
        row("core", "earnings_reported", 1, 4, 4, 3, 1850),
      ],
      words: null,
    },
    stats_error: null,
    files: [
      {
        label: "Database",
        path: "tools/trading-desk/.state/desk.db",
        exists: true,
        modified: iso(Date.now() - hour),
      },
      {
        label: "Backups",
        path: "tools/trading-desk/.state/backups",
        exists: true,
        modified: iso(Date.now() - 20 * hour),
      },
      { label: "Plans", path: "tools/trading-desk/.state/plans", exists: false, modified: null },
      {
        label: "Daemon log",
        path: "tools/trading-desk/.state/logs/daemon.log",
        exists: true,
        modified: iso(Date.now() - 2 * MS_PER_MINUTE),
      },
    ],
  };
}

/** The seeded Recent activity rows. */
export function tradingActivity() {
  const rows = [
    ["halted", "core halted (drawdown limit)"],
    ["usage", "usage out ended"],
    ["paused", "income paused"],
    ["cleared", "swing: last error cleared"],
    ["daemon", "daemon up"],
  ];
  return rows.map(([kind, text], index) => ({
    at: iso(Date.now() - (index + 1) * 37 * MS_PER_MINUTE),
    kind,
    text,
  }));
}
