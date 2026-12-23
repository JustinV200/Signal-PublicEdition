// The Rooms tool page's routes: GET page and POST settings, check and chat. Dev only.
import * as page from "../data/page.mjs";

const HANG_MS = 60_000;
const NOTHING_SAVED = { set: [], errors: {}, reruns: {}, placeholders_left: [], messages: [] };

// `--page-state loading`: the view never arrives, so a page waits on it with the rest in hand.
function pageRead(ctx, res, query, json) {
  if (ctx.pageState === "loading") {
    const parts = (query.get("parts") ?? "status,settings,activity,view,advanced").split(",");
    const rest = parts.filter((part) => part !== "view");
    if (rest.length === 0)
      return void setTimeout(() => json(res, 504, { error: "slow" }), HANG_MS).unref();
    query.set("parts", rest.join(","));
  }
  if ((query.get("parts") ?? "view").includes("view")) ctx.viewReads += 1;
  const options = { pageState: ctx.pageState, reads: ctx.viewReads };
  json(res, 200, page.toolPage(ctx.state, query, options));
}

/** Answers one `/api/tools/rooms/{verb}` request. */
export async function toolRoute(ctx, req, res, url, verb, { json, readJson, emit, newId }) {
  if (verb === "page") return pageRead(ctx, res, url.searchParams, json);
  const body = await readJson(req);
  if (verb === "check") return json(res, 200, page.checkReply(ctx.state));
  if (verb === "settings") return json(res, 200, NOTHING_SAVED);
  const id = newId("m");
  const at = new Date().toISOString();
  emit("message", { id, role: "you", kind: "chat", at, text: String(body.text ?? "") });
  json(res, 202, { id });
}
