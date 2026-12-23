// The mock's throttled mode (GET and POST /api/throttled-mode, the `throttled_mode` event).
// `--throttled on` (default) starts it on with 2 at once, `off` off; `old` is a daemon too old to
// know it (no switch); `fail` refuses every change; `slow` answers after 3 s. While it is on
// (all but `off` and `old`), the managers of `--home-tree` that would idle wait for a turn.
const SLOW_MS = 3000;
const REFUSED = { error: "the sessions daemon didn't answer" };

let kind = "on";
const mode = { on: true, agents: 2, working: 2, waiting: 0 };

/** Reads the flag and sends the first event. */
export function seedThrottled(emit, args) {
  if (typeof args.throttled === "string") kind = args.throttled;
  mode.on = args.throttled !== undefined && kind !== "off";
  emit("throttled_mode", kind === "old" ? { on: null } : { ...mode });
}

/** The tree with its idle managers waiting for a turn, while the mode is on. */
export function withWaits(payload) {
  if (!mode.on || kind === "old") return payload;
  const managers = payload.tree.managers.map((node) =>
    node.state === "idle" && node.activity === "active"
      ? { ...node, waits_turn: true, queued_count: 1 }
      : node,
  );
  return { tree: { ...payload.tree, managers } };
}

/** The route; false when the request isn't for it. */
export async function handleThrottled(req, res, url, { json, readJson, emit, emitTree }) {
  if (url.pathname !== "/api/throttled-mode") return false;
  if (kind === "fail") return (json(res, 502, REFUSED), true);
  const change = req.method === "POST" ? await readJson(req) : {};
  if (kind === "slow") await new Promise((resolve) => setTimeout(resolve, SLOW_MS));
  Object.assign(mode, change);
  emit("throttled_mode", { ...mode });
  emitTree();
  return (json(res, 200, mode), true);
}
