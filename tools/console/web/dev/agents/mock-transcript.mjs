// The mock's subagent transcripts (`--home-tree ...` plus `--transcript normal|big|missing|fail`):
// GET /api/agents/{agent}/subagents/{sub}/transcript as the daemon pages it. Offsets are
// made up (entry i sits at 100 + 100 * i bytes, the prompt is line 1), so paging by offset works
// like the real thing. `sub-live` grows by 2 entries per read of newer pages and finishes
// 30 s after it is first read (a final text, and the tree flips it to `done`); every other
// subagent has a finished log. Hooked from mock-home-tree.mjs.
//
//   normal   ~40 entries: a 300-line result, an error result, a long prompt, and results holding
//            <script> and <b> (the page must show them as text); one page
//   big      4 pages of 12 entries (Show earlier three times)
//   missing  {found:false}: no log on disk yet
//   fail     502 {error}

const LINE_BYTES = 100;
const FIRST_OFFSET = 100;
const LIVE_FINISH_MS = 30_000;
const LIVE_START_ENTRIES = 14;
const LIVE_STEP_ENTRIES = 2;
const NORMAL_ENTRIES = 40;
const BIG_PAGE = 12;
const BIG_ENTRIES = BIG_PAGE * 4;
const LIVE_ID = "sub-live";
const START = Date.now();

const live = { entries: LIVE_START_ENTRIES, firstReadAt: 0, isDone: false };

const offsetOf = (index) => FIRST_OFFSET + index * LINE_BYTES;
const at = (index, total) => new Date(START - (total - index) * 20_000).toISOString();

/** The result text for entry i (a step number mod 3 == 2 is a result). */
function resultText(index) {
  if (index === 2)
    return Array.from({ length: 300 }, (_, n) => `line ${n + 1}: some output`).join("\n");
  if (index === 5) return "Error: ENOENT: no such file\n<script>alert(1)</script>\n<b>bold?</b>";
  if (index === 8) return "<img src=x onerror=alert(1)> [a link](https://example.com) <b>bold?</b>";
  return `ok, step ${index}`;
}

/** Entry `index` of a log of `total` entries; the last one of a finished log is a final text. */
function entryAt(index, total, isFinal) {
  const base = { at: at(index, total), offset: offsetOf(index) };
  const step = Math.floor(index / 3);
  if (isFinal && index === total - 1)
    return {
      kind: "text",
      text: "Done. Found two minor issues, both fixed.\n- the plan's date\n- a stray tab",
      ...base,
    };
  if (index % 3 === 0)
    return { kind: "text", text: `Step ${step + 1}: looking at the next file.`, ...base };
  if (index % 3 === 1)
    return {
      kind: "tool_call",
      name: step % 2 ? "Read" : "Bash",
      tool_use_id: `tu-${step}`,
      input: `{"path":"src/file-${step}.ts"}`,
      ...base,
    };
  return {
    kind: "tool_result",
    tool_use_id: `tu-${step}`,
    text: resultText(index),
    is_error: index === 5,
    ...base,
  };
}

const PROMPT = {
  kind: "prompt",
  text: `Review the weekly plan and report anything wrong. ${"Check every date, every project name and every link. ".repeat(12)}`,
  at: new Date(START - 3_600_000).toISOString(),
  offset: 0,
};

/** How big this subagent's log is now, and whether it is finished. */
function logOf(subId, args, finishSub) {
  if (subId !== LIVE_ID) {
    const total = args.transcript === "big" ? BIG_ENTRIES : NORMAL_ENTRIES;
    return { total, isFinished: true };
  }
  live.firstReadAt ||= Date.now();
  if (!live.isDone && Date.now() - live.firstReadAt >= LIVE_FINISH_MS) {
    live.isDone = true;
    live.entries += 1; // The final text.
    finishSub(subId);
  }
  return { total: live.entries, isFinished: live.isDone };
}

/** The page for the query; `after` and `before` are offsets of a line start. */
function pageOf(total, isFinished, query, pageSize) {
  const indexOf = (offset) =>
    Math.max(0, Math.min(total, Math.round((offset - FIRST_OFFSET) / LINE_BYTES)));
  let from = Math.max(0, total - pageSize);
  let to = total;
  if (query.get("after") !== null) {
    from = indexOf(Number(query.get("after")));
    to = Math.min(total, from + pageSize);
  } else if (query.get("before") !== null) {
    to = indexOf(Number(query.get("before")));
    from = Math.max(0, to - pageSize);
  }
  return {
    found: true,
    kind: "implementer",
    description: "",
    finished: isFinished,
    size: offsetOf(total),
    start: offsetOf(from),
    end: offsetOf(to),
    has_earlier: from > 0,
    prompt: PROMPT,
    entries: Array.from({ length: to - from }, (_, n) => entryAt(from + n, total, isFinished)),
  };
}

/**
 * The transcript route; false when the request isn't one.
 * @param {(subId: string) => void} finishSub Flips the subagent to `done` in the tree.
 */
export function handleTranscript(req, res, url, { json, args, describe, finishSub }) {
  const match = /^\/api\/agents\/([^/]+)\/subagents\/([^/]+)\/transcript$/.exec(url.pathname);
  if (!match || req.method !== "GET") return false;
  const subId = decodeURIComponent(match[2]);
  if (args.transcript === "fail")
    return (json(res, 502, { error: "the sessions daemon isn't answering" }), true);
  if (args.transcript === "missing") return (json(res, 200, { found: false }), true);
  const { total, isFinished } = logOf(subId, args, finishSub);
  const pageSize = args.transcript === "big" ? BIG_PAGE : 200;
  const page = pageOf(total, isFinished, url.searchParams, pageSize);
  // A running subagent grows by two entries every time its newer pages are read.
  if (subId === LIVE_ID && !live.isDone && url.searchParams.get("after") !== null)
    live.entries += LIVE_STEP_ENTRIES;
  return (json(res, 200, { ...page, description: describe(subId) }), true);
}
