// The mock's Home agent tree (`--home-tree mixed|crowded|none-inactive`): managers with the
// daemon's activity, pins, order and unread counts, and the routes that change them. Hooked from
// mock-agents.mjs. Flags: `--close-check fail` (the check answers 502), `--close-fail` (the first
// id of a close is skipped with a reason), `--transcript normal|big|missing|fail` (a subagent's
// transcript: mock-transcript.mjs), `--new-reply-every <s>` (a random unpinned manager
// gets a new message and moves up, to try the hold-under-the-cursor rule).
//
// The order is the daemon's: Pinned in the order pinned, then newest interaction or message first.
import { scenarioManagers } from "./mock-home-tree-data.mjs";
import { handleTranscript } from "./mock-transcript.mjs";

const OPENED_DELAY_MS = 300;
const MAIN_ID = "main-0001";
const POST_PATHS = ["remove", "pin", "opened", "read"].map((name) => `/api/agent/${name}`);
const state = { managers: null, clock: 100, pinClock: 10, mainUnread: 1 };

/** The managers in this run, built once from the scenario. */
function managers(args) {
  const scenario = ["crowded", "none-inactive"].includes(args["home-tree"])
    ? args["home-tree"]
    : "mixed";
  state.managers ??= scenarioManagers(scenario);
  return state.managers;
}

/** The daemon's order: Pinned by pin order, then the rest by recency, newest first. */
function ordered(args) {
  const pinned = managers(args).filter((node) => node.pinSeq !== null);
  const rest = managers(args).filter((node) => node.pinSeq === null);
  return [
    ...pinned.sort((a, b) => a.pinSeq - b.pinSeq),
    ...rest.sort((a, b) => b.recency - a.recency),
  ];
}

/** A manager as the tree event carries it: the mock's bookkeeping dropped, `pinned` added. */
function wireNode(node) {
  const wire = { ...node, pinned: node.pinSeq !== null };
  for (const key of ["recency", "pinSeq", "check"]) delete wire[key];
  return wire;
}

/**
 * The tree event for a home-tree run.
 * @param {object} main The mock's main node.
 * @param {string | undefined} mainState Main's state while a turn runs; idle otherwise.
 */
export function homeTreeEvent(args, main, mainState) {
  const node = { ...main, state: mainState ?? "idle", current_task: "", unread: state.mainUnread };
  return { tree: { main: node, managers: ordered(args).map(wireNode) } };
}

/** With `--new-reply-every <s>`: a random unpinned manager gets a message, then `emitTree`. */
export function seedHomeTree(args, emitTree) {
  const seconds = Number(args["new-reply-every"]);
  if (!args["home-tree"] || !(seconds > 0)) return;
  setInterval(() => {
    const open = managers(args).filter((node) => node.pinSeq === null);
    const node = open[Math.floor(Math.random() * open.length)];
    if (!node) return;
    node.unread += 1;
    node.recency = state.clock++;
    emitTree();
  }, seconds * 1000);
}

const find = (args, id) => managers(args).find((node) => node.id === id);

/** What a close would cancel, as GET /api/agent/remove-check replies. */
function checkReply(node) {
  return {
    name: node.name,
    pinned: node.pinSeq !== null,
    branch: node.branch,
    target: "main",
    ...node.check,
  };
}

/** One id of POST /api/agent/remove: why it is kept (null: closed). */
function skipReason(args, id, isOnlyInactive, isFirst) {
  const node = find(args, id);
  if (args["close-fail"] && isFirst) return "the sessions daemon couldn't stop it";
  if (!node) return "it's gone already";
  if (!isOnlyInactive) return null;
  if (node.pinSeq !== null) return "it's pinned";
  return node.activity === "inactive" ? null : "it's active again";
}

/** The home-tree routes; false when the route isn't one of them or the flag is off. */
export async function handleHomeTree(req, res, url, { json, readJson, emitTree, args }) {
  if (!args["home-tree"]) return false;
  const describe = (subId) =>
    managers(args)
      .flatMap((node) => node.subagents)
      .find((sub) => sub.id === subId)?.description ?? "";
  const finishSub = (subId) => {
    for (const node of managers(args))
      for (const sub of node.subagents) if (sub.id === subId) sub.state = "done";
    emitTree();
  };
  if (handleTranscript(req, res, url, { json, args, describe, finishSub })) return true;
  const path = url.pathname;
  if (path === "/api/agent/remove-check" && req.method === "GET") {
    const node = find(args, url.searchParams.get("agent"));
    if (args["close-check"] === "fail" || !node)
      return (json(res, 502, { error: "the sessions daemon isn't answering" }), true);
    return (json(res, 200, checkReply(node)), true);
  }
  // Only read the body of our own routes: the next handler needs the others' unread.
  if (req.method !== "POST" || !POST_PATHS.includes(path)) return false;
  const body = await readJson(req);
  if (path === "/api/agent/remove") {
    const removed = [];
    const skipped = [];
    body.agents.forEach((id, index) => {
      const reason = skipReason(args, id, body.onlyInactive === true, index === 0);
      if (reason) return skipped.push({ agent: id, reason });
      state.managers = managers(args).filter((node) => node.id !== id);
      removed.push(id);
    });
    emitTree();
    return (json(res, 200, { removed, skipped }), true);
  }
  if (path === "/api/agent/pin") {
    const node = find(args, body.agent);
    if (node) node.pinSeq = body.pinned ? (node.pinSeq ?? state.pinClock++) : null;
    emitTree();
    return (json(res, 200, { pinned: Boolean(node && node.pinSeq !== null) }), true);
  }
  if (path === "/api/agent/opened") {
    // Late, so the page's hold rule (a row stays under the cursor) can be seen working.
    setTimeout(() => {
      const node = find(args, body.agent);
      if (node) node.recency = state.clock++;
      emitTree();
    }, OPENED_DELAY_MS);
    return (json(res, 200, { ok: true }), true);
  }
  if (path === "/api/agent/read") {
    for (const node of managers(args)) if (!body.agent || node.id === body.agent) node.unread = 0;
    if (!body.agent || body.agent === MAIN_ID) state.mainUnread = 0;
    emitTree();
    return (json(res, 200, { ok: true }), true);
  }
  return false;
}
