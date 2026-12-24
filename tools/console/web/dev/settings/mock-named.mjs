// The mock's Settings > Named managers. `--named <state>` picks what it shows: none (default),
// some, unreadable (damaged file with a good copy), unreadable-nocopy, or in-use (`some`, but the
// first read and every change are refused, as while another program holds the file). With `some`,
// saving a name already taken is refused; `--daemon-down` refuses Open. Changes stay until it
// restarts.
const DOWN_WORDS = "Signal's agent service isn't answering. Try again in a moment.";
const IN_USE_WORDS = "The file is in use. Try again.";
const MAX_NAME = 60;
const MAX_INSTRUCTIONS = 8000;

const SOME = [
  {
    id: "1a2b3c4d",
    name: "Chief of staff",
    model: "opus",
    repo: null,
    instructions:
      "Keep my week in order. Start every answer with what is due soonest, then what can wait.\nNever send anything without asking.",
  },
  {
    id: "5e6f7a8b",
    name: "Study partner with a rather long name for a manager",
    model: "local/example-27b",
    // Not in the mock's repo list: a long folder name, shown as not found in the form.
    repo: "C:\\code\\course-notes-and-practice-exams",
    instructions: "",
  },
  { id: "9c0d1e2f", name: "Shop", model: null, repo: "C:\\code\\webshop", instructions: "Hi." },
];

let managers = null;
let isUnreadable = false;
let isReadRefused = false;
let nextId = 1;
// The agents made by Open, by setup id. The first is already running, on another model.
const opened = new Map([["1a2b3c4d", { model: "sonnet", model_label: "Sonnet" }]]);

function start(mode) {
  if (managers) return;
  isUnreadable = mode.startsWith("unreadable");
  isReadRefused = mode === "in-use";
  managers = mode === "some" || mode === "in-use" ? structuredClone(SOME) : [];
}

/** The tree's nodes for the named managers that have an agent; `node` is mock-agents' builder. */
export function namedNodes(mode, node) {
  if (typeof mode !== "string") return [];
  start(mode);
  return managers
    .filter((manager) => opened.has(manager.id))
    .map((manager) =>
      node(`named-${manager.id}`, "manager", manager.name, {
        named: manager.id,
        ...opened.get(manager.id),
      }),
    );
}

function refusal({ id, name, instructions }) {
  if (!String(name).trim()) return "Give it a name.";
  if ([...name.trim()].length > MAX_NAME) return "Keep the name to 60 characters or fewer.";
  const taken = managers.some(
    (other) => other.id !== id && other.name.toLowerCase() === name.trim().toLowerCase(),
  );
  if (taken) return `A named manager is already called "${name.trim()}". Pick another name.`;
  if ([...instructions].length > MAX_INSTRUCTIONS)
    return "Keep the instructions to 8000 characters or fewer.";
  return null;
}

function save(body) {
  const manager = { ...body, id: body.id ?? `0000000${nextId++}`, name: body.name.trim() };
  const at = managers.findIndex((other) => other.id === manager.id);
  if (at < 0) managers.push(manager);
  else managers[at] = manager;
  return manager;
}

/** Answers the named managers routes; false when the request isn't one of them. */
export async function handleNamed(req, res, url, { json, readJson, emitTree, args }) {
  if (!url.pathname.startsWith("/api/named-managers")) return false;
  const mode = typeof args.named === "string" ? args.named : "none";
  start(mode);
  const route = url.pathname.slice("/api/named-managers".length);
  if (req.method === "GET" && isReadRefused) {
    isReadRefused = false;
    json(res, 409, { error: IN_USE_WORDS });
    return true;
  }
  if (req.method === "GET") {
    json(res, 200, { managers, isUnreadable, hasLastGood: mode !== "unreadable-nocopy" });
    return true;
  }
  const body = await readJson(req);
  if (route === "/restore") {
    const restored = mode !== "unreadable-nocopy";
    isUnreadable = false;
    managers = restored ? structuredClone(SOME) : [];
    json(res, 200, { restored });
  } else if (route === "/open") {
    const found = managers.find((manager) => manager.name === body.name);
    if (args["daemon-down"]) json(res, 502, { error: DOWN_WORDS });
    else if (!found) json(res, 409, { error: `No named manager is called "${body.name}".` });
    else {
      const model = found.model ?? "opus";
      if (!opened.has(found.id)) opened.set(found.id, { model, model_label: model });
      emitTree();
      json(res, 200, { agent: `named-${found.id}`, name: found.name });
    }
  } else if (mode === "in-use") {
    json(res, 409, { error: IN_USE_WORDS });
  } else if (isUnreadable) {
    json(res, 409, { error: "The file is damaged. Restore it first." });
  } else if (route === "/delete") {
    managers = managers.filter((manager) => manager.id !== body.id);
    json(res, 200, {});
  } else {
    const error = refusal(body);
    if (error) json(res, 409, { error });
    else json(res, 200, { manager: save(body) });
  }
  return true;
}
