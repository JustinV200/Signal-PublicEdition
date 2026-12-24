// The mock's shell routes: GET/POST /api/ui/prefs (the header's usage windows) and GET/POST /api/tools/switches (the mock registry's tools in
// mixed states, with the server's rules: needs, dependents, refusals). `--usage-windows fiveHour` (comma list, `none` for empty) picks the
// header's windows, `--usage-off` starts the usage tool switched off, `--switch-fail`
// makes every flip answer "setup is busy" and `--tool-tabs` shows the usage tab and adds
// an Analysis chamber row and a Scheduler row (their pages are in toolpages/), `--comms-tabs`
// shows the Calendar tab, adds a Mail digest row and sets Texts up with its tab (the comms pages), `--desk-tabs` also shows
// the Vault and Browser tabs (off by default, as setup leaves them) and adds
// rows for trading-desk, jobhunt and keyforge (toolpages/desk/), `--hardware-tabs` turns the
// audiohub, whiteboard and sleepmode rows set up, Active and Show tab on, and `--linux` makes
// those three not set up (no tab, as on Linux, where the tools are Windows-only). Picks hold
// until restart. `--rooms <state>` adds a Rooms row with its tab (toolpages/comms/rooms/).
// `mockToolActive` gives the setup mock's health rows the same Active switch.
const WINDOWS = ["fiveHour", "sevenDay"];

function row(id, name, extra = {}) {
  const base = { setUp: true, active: true, showTab: true, needs: [], dependents: [] };
  return { id, name, switches: ["active", "showTab"], ...base, ...extra };
}

// The live rows, set by makeUiHandler (a module variable so the setup mock can read them).
let liveRows = [];

/** The Active switch of tool `id`: its live row's, true for a tool with no row. */
export function mockToolActive(id) {
  return liveRows.find((r) => r.id === id)?.active ?? true;
}

// The hardware tools' rows with `--hardware-tabs`: set up, Active and Show tab on.
const HARDWARE_ROWS = {
  audiohub: { name: "Voice and music control" },
  whiteboard: { name: "Projector whiteboard" },
  sleepmode: { name: "Sleep mode" },
};

/** The hardware rows for `--hardware-tabs` / `--linux` (Linux: not set up, so no tab). */
function withHardwareTabs(rows, args) {
  if (!args["hardware-tabs"] && !args.linux) return rows;
  return rows.map((r) => {
    if (!(r.id in HARDWARE_ROWS)) return r;
    const tabs = Boolean(args["hardware-tabs"]);
    return { ...r, ...HARDWARE_ROWS[r.id], active: true, showTab: tabs, setUp: !args.linux };
  });
}

/** The starting prefs and rows for `args`; rows are ids of the mock setup registry. */
function startUi(args) {
  const asked =
    typeof args["usage-windows"] === "string" ? args["usage-windows"].split(",") : WINDOWS;
  return {
    prefs: {
      usageWindows: WINDOWS.filter((name) => asked.includes(name)),
    },
    rows: withHardwareTabs(
      [
        row("console", "Console", { switches: ["showTab"] }),
        row("sessions", "Sessions", { switches: ["showTab"] }),
        row("usage", "Usage", { active: !args["usage-off"], showTab: Boolean(args["tool-tabs"]) }),
        ...(args["tool-tabs"]
          ? [
              row("analysis-chamber", "Analysis chamber"),
              row("scheduler", "Scheduler", { needs: ["sessions"] }),
            ]
          : []),
        ...(args["desk-tabs"]
          ? [
              row("trading-desk", "Trading desk"),
              row("jobhunt", "Job hunt", { needs: ["browser"] }),
              row("keyforge", "KeyForge"),
            ]
          : []),
        row("mail", "Mail"),
        ...(args["comms-tabs"]
          ? [row("mail-digest", "Mail digest", { needs: ["mail"] })]
          : []),
        row("calendar", "Calendar", { needs: ["mail"], showTab: Boolean(args["comms-tabs"]) }),
        row("vault", "Vault", { showTab: Boolean(args["desk-tabs"]) }),
        row("browser", "Browser", { needs: ["vault"], showTab: Boolean(args["desk-tabs"]) }),
        row("whiteboard", "Whiteboard", { active: false, showTab: false }),
        row("sleepmode", "Sleep mode", { needs: ["whiteboard"] }),
        row("audiohub", "Voice"),
        row("fleet", "Fleet", { showTab: Boolean(args["hardware-tabs"]) }),
        row("brief", "Brief"),
        row("copytone", "Copytone", { active: false, showTab: false }),
        row("rcs", "Texts", {
          setUp: Boolean(args["comms-tabs"]),
          showTab: Boolean(args["comms-tabs"]),
        }),
      ],
      args,
    ).concat(args.rooms ? [row("rooms", "Rooms")] : []),
  };
}

/** Each row's dependents: the set-up, Active rows whose `needs` name it (direct only). */
function withDependents(rows) {
  return rows.map((r) => ({
    ...r,
    dependents: rows.filter((o) => o.setUp && o.active && o.needs.includes(r.id)).map((o) => o.id),
  }));
}

/** Applies one POST body to the rows: the server's refusals, then the flip. */
function flip(rows, body) {
  const target = rows.find((r) => r.id === body.tool);
  if (!target) return { status: 400, reply: { error: "no such tool" } };
  const switched = [target.id];
  if (body.active === false) {
    const blockedBy = withDependents(rows).find((r) => r.id === target.id).dependents;
    if (blockedBy.length > 0 && !body.withDependents) {
      return {
        status: 409,
        reply: { error: "other tools are involved: nothing changed", blockedBy },
      };
    }
    for (const id of blockedBy) rows.find((r) => r.id === id).active = false;
    switched.push(...blockedBy);
  }
  if (body.active === true) {
    const off = target.needs.filter((id) => !rows.find((r) => r.id === id)?.active);
    if (off.length > 0 && !body.withNeeds) {
      return {
        status: 409,
        reply: { error: "other tools are involved: nothing changed", blockedBy: off },
      };
    }
    for (const id of off) rows.find((r) => r.id === id).active = true;
    switched.push(...off);
  }
  if (typeof body.active === "boolean") target.active = body.active;
  if (body.showTab === true && !target.active) {
    return {
      status: 400,
      reply: { error: `turn ${target.id} Active on first: Show tab only works while it's on` },
    };
  }
  if (typeof body.showTab === "boolean") target.showTab = body.showTab;
  const all = withDependents(rows);
  const changed = switched.map((id) => all.find((r) => r.id === id));
  return { status: 200, reply: { ...target, switched, rows: changed, reload: { ok: true } } };
}

/**
 * The handler for the two routes, started from the mock's `args`; it resolves
 * false for any other path.
 */
export function makeUiHandler(args) {
  const ui = startUi(args);
  liveRows = ui.rows;
  return async function handleUi(req, res, url, { json, readJson }) {
    if (url.pathname === "/api/ui/prefs") {
      if (req.method === "POST") Object.assign(ui.prefs, await readJson(req));
      json(res, 200, ui.prefs);
      return true;
    }
    if (url.pathname !== "/api/tools/switches") return false;
    if (req.method !== "POST") {
      json(res, 200, { tools: withDependents(ui.rows), checkedAt: new Date().toISOString() });
      return true;
    }
    const body = await readJson(req);
    if (args["switch-fail"]) {
      json(res, 409, { error: "setup is busy with another run; try again when it ends" });
      return true;
    }
    const { status, reply } = flip(ui.rows, body);
    json(res, status, reply);
    return true;
  };
}
