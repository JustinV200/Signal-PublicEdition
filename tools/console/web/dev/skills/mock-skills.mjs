// The mock's Settings > Skills routes (c02a, c02b): the catalog, the waiting imports, import
// with its refusals and name clash, review, approve (which holds while the "desktop dialog"
// is up) and discard. Reached through mock-commands.mjs (see its header). Make one is in
// mock-skill-make.mjs.
// Flags: `--skills-slow` (GET waits 3 s), `--skills-fail` (GET answers 500), `--skills-empty`
// (no skills, nothing waiting), `--no-skill-creator` (no skill-creator row), `--reimport`
// (every review carries a diff), `--approve installed|denied|changed|daemon|gone` (default
// installed), `--dialog-ms N` (how long Approve holds, default 4000), `--skills-hidden`
// (files full of hidden characters, long lines and a long file; add `--reimport` for a line
// ending change), `--skills-incomplete` (rows that can't be read, so no Approve),
// `--skills-many` (300 files), `--skills-keys N` (allowed-tools, hooks and N filler keys, and a
// mid-line command fence), `--skills-large` (slow to count).
import { handleMake } from "./mock-skill-make.mjs";
import { reviewOf, WORDS } from "./mock-skill-files.mjs";
import { SHAPES } from "./mock-skill-shapes.mjs";
import { COMMAND_NAMES } from "../mock-command-table.mjs";
import { SKILLS, USER, summaryFields } from "./mock-skill-table.mjs";

const SLOW_MS = 3000;
const IMPORT_MS = 800;
const DEFAULT_DIALOG_MS = 4000;
const NAME_RULE = /^[a-z0-9-]{1,64}$/;
const FIRST_SOURCE = "folder C:\\Users\\you\\Downloads\\meeting-notes";

/** The mock's one store: built on the first skills request, from the flags. */
let store = null;

function catalogRows(args) {
  return SKILLS.filter(([name]) => !(args["no-skill-creator"] && name === "skill-creator")).map(
    ([name, source, folder, description, extra = {}]) => {
      const valid = NAME_RULE.test(name);
      const shared = extra.unique === false;
      return {
        name,
        description,
        ...summaryFields(name, description),
        source,
        path: `${folder}${name}`,
        valid,
        unique: !shared && valid,
        problem: valid
          ? shared
            ? `2 skills share the name '${name}'.`
            : ""
          : "The name must be 1 to 64 characters of a-z, 0-9 and -.",
      };
    },
  );
}

function start(args) {
  const empty = Boolean(args["skills-empty"]);
  return {
    catalog: empty ? [] : catalogRows(args),
    pending: empty ? [] : [{ name: "meeting-notes", source: FIRST_SOURCE, importedAt: Date.now() }],
    // name -> "changed" once an Approve was answered with a fresh review.
    snapshots: new Map(),
  };
}

function reviewFor(name, args) {
  const item = store.pending.find((row) => row.name === name);
  const isReimport =
    Boolean(args.reimport) || store.catalog.some((s) => s.name === name && s.source === "user");
  return (
    item &&
    reviewOf(name, item.source, {
      isReimport,
      isChanged: store.snapshots.has(name),
      shape: Object.keys(SHAPES).find((key) => args[`skills-${key}`]),
      isIncomplete: Boolean(args["skills-incomplete"]),
      keys: args["skills-keys"],
    })
  );
}

/** The import's refusal in words, or null when it can go ahead. */
function refusal(body, name) {
  const where = String(body.source ?? "");
  if (body.kind === "git" && !where.startsWith("https://")) return WORDS.notHttps;
  if (where.includes("symlink")) return WORDS.link;
  if (where.includes("big")) return WORDS.big;
  if (COMMAND_NAMES.includes(name)) return WORDS.command(name);
  if (where.includes("daemon")) return WORDS.daemon;
  if (!NAME_RULE.test(name)) return WORDS.badName(name);
  return null;
}

/** A taken name as c02b's 409 body, or null. `canReplace` is true for Yours or a waiting import. */
function clashFor(body, name) {
  if (body.replace) return null;
  const held = store.catalog.find((s) => s.name === name);
  if (held && held.source !== "user") {
    return { error: WORDS.signalTaken(name), clash: { name, canReplace: false } };
  }
  const isWaiting = store.pending.some((row) => row.name === name);
  if (held || isWaiting) return { error: WORDS.taken(name), clash: { name, canReplace: true } };
  return null;
}

function nameOf(body) {
  if (body.name) return body.name;
  const last =
    String(body.source ?? "")
      .split(/[\\/]/)
      .filter(Boolean)
      .pop() ?? "";
  return last.replace(/\.git$/, "");
}

async function importRoute(res, body, { json }) {
  const name = nameOf(body);
  const refused = refusal(body, name);
  if (refused) return json(res, 409, { error: refused });
  const clash = clashFor(body, name);
  if (clash) return json(res, 409, clash);
  await new Promise((done) => setTimeout(done, IMPORT_MS));
  const source = `${body.kind} ${body.source}`;
  store.pending = store.pending.filter((row) => row.name !== name);
  store.pending.push({ name, source, importedAt: Date.now() });
  store.snapshots.delete(name);
  const review = reviewFor(name, {});
  return json(res, 200, {
    name,
    source,
    fileCount: review.fileCount,
    digest: review.digest,
    replaces: Boolean(body.replace),
  });
}

async function approveRoute(res, body, args, { json }) {
  const { name, digest } = body;
  const mode = typeof args.approve === "string" ? args.approve : "installed";
  const holdMs = Number(args["dialog-ms"] ?? DEFAULT_DIALOG_MS);
  await new Promise((done) => setTimeout(done, holdMs));
  const review = reviewFor(name, args);
  if (!review || mode === "gone") return json(res, 409, { error: WORDS.gone(name) });
  if (mode === "daemon") return json(res, 409, { error: WORDS.daemon });
  if (mode === "changed" && digest === review.digest && !store.snapshots.has(name)) {
    store.snapshots.set(name, "changed");
    return json(res, 409, { error: WORDS.changed, review: reviewFor(name, args) });
  }
  if (digest !== review.digest) return json(res, 409, { error: WORDS.changed, review });
  if (mode === "denied") return json(res, 200, { installed: false, reason: WORDS.notInstalled });
  store.pending = store.pending.filter((row) => row.name !== name);
  store.catalog = store.catalog.filter((s) => !(s.name === name && s.source === "user"));
  store.catalog.push({
    name,
    description: "Turn a meeting transcript into decisions, owners and dates",
    source: "user",
    path: `${USER}${name}`,
    valid: true,
    unique: true,
    problem: "",
  });
  return json(res, 200, { installed: true, name });
}

/** The skills routes; false when the route isn't one of them. */
export async function handleSkills(req, res, url, ctx) {
  const { json, readJson, args } = ctx;
  if (!url.pathname.startsWith("/api/skills")) return false;
  store ??= start(args);
  if (await handleMake(req, res, url, { ...ctx, store })) return true;
  if (req.method === "GET" && url.pathname === "/api/skills") {
    if (args["skills-slow"]) await new Promise((done) => setTimeout(done, SLOW_MS));
    if (args["skills-fail"])
      return json(res, 500, { error: "the skills folder couldn't be read" }) ?? true;
    return json(res, 200, { skills: store.catalog }) ?? true;
  }
  if (req.method === "GET" && url.pathname === "/api/skills/pending") {
    return json(res, 200, { pending: store.pending }) ?? true;
  }
  if (req.method !== "POST") return false;
  const body = await readJson(req);
  const routes = {
    "/api/skills/import": () => importRoute(res, body, ctx),
    "/api/skills/approve": () => approveRoute(res, body, args, ctx),
    "/api/skills/review": () => {
      const review = reviewFor(body.name, args);
      return review ? json(res, 200, review) : json(res, 409, { error: WORDS.gone(body.name) });
    },
    "/api/skills/discard": () => {
      const before = store.pending.length;
      store.pending = store.pending.filter((row) => row.name !== body.name);
      return json(res, 200, { removed: store.pending.length < before });
    },
  };
  const route = routes[url.pathname];
  if (!route) return false;
  await route();
  return true;
}
