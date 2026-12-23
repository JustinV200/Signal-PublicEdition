// The mock's New manager routes (`--owner-start <state>`): asking (default, the window stays
// open), started, denied, failed, unknown, or slow (the POST never answers). Hooked from
// mock-agents.mjs. No window is ever opened. The repos list is mock-scheduler's.
const START = "/api/agent/owner-start";
const RESULT = "/api/agent/owner-start/result";

/** The daemon's five-field reply for this state. */
function reply(request, state) {
  return {
    request,
    state,
    reason: state === "denied" ? "no_answer" : null,
    agent: state === "started" ? "s-1a2b3c4d" : null,
    error: state === "failed" ? "git couldn't make the worktree" : "",
  };
}

/** The two routes; false for every other one. */
export async function handleOwnerStart(req, res, url, { json, readJson, args }) {
  if (req.method !== "POST" || (url.pathname !== START && url.pathname !== RESULT)) return false;
  const { request } = await readJson(req);
  const state = typeof args["owner-start"] === "string" ? args["owner-start"] : "asking";
  if (state === "slow") return true; // left open: the page shows `Working…`
  // Only a result can say `unknown`, so there the POST's answer is lost.
  if (state === "unknown" && url.pathname === START)
    return (json(res, 502, { error: "the sessions daemon couldn't be reached" }), true);
  return (json(res, 200, reply(request, state)), true);
}
