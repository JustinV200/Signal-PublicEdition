// The mock's slash-command routes (c03): GET /api/agent/commands (session
// commands, prompt commands and skills, in c03's shapes and words) and POST
// /api/agent/command. Flags: `--commands-unsupported` (context greyed),
// `--commands-fail` (GET answers 502), `--commands-slow` (GET waits 3 s),
// `--no-skills` (no skill rows). The skills routes (Settings > Skills, with their own flags,
// see skills/mock-skills.mjs) are reached through `handleCommands` too: mock-server.mjs is
// past the size where it should grow, so this one call keeps its edit out of it.
import { handleSkills } from "./skills/mock-skills.mjs";
import { SKILLS, summaryFields } from "./skills/mock-skill-table.mjs";
import { PROMPTS, SESSION } from "./mock-command-table.mjs";

const SLOW_MS = 3000;
const SENT_AFTER_MS = 300;
function rows(args) {
  const session = SESSION.map(([name, description, aliases]) => {
    const off = args["commands-unsupported"] && name === "context";
    return {
      name,
      description,
      kind: "session",
      supported: !off,
      reason: off ? "Agent 'codex' can't do /context." : "",
      aliases,
    };
  });
  const prompts = PROMPTS.map(([name, description]) => ({
    name,
    description,
    kind: "prompt",
    supported: true,
    reason: "",
    aliases: [],
  }));
  const skills = args["no-skills"]
    ? []
    : SKILLS.map(([name, source, folder, description, extra = {}]) => ({
        name,
        description,
        ...summaryFields(name, description),
        kind: "skill",
        supported: true,
        reason: "",
        aliases: [],
        source,
        path: `${folder}${name}`,
        unique: true,
        ...extra,
      }));
  return [...session, ...prompts, ...skills];
}

const READOUTS = {
  context: "Context: 31% used (62k of 200k tokens).",
  cost: "This session has cost $1.42.",
  clear: "Cleared.",
  compact: "Compacting.",
  stop: "Stopped.",
};

/** The refusal for a command the mock won't run (words as c03's), or null. */
function refusal(row, name, body) {
  if (!row) return `There is no command or skill named '${name}'.`;
  if (!row.supported) return row.reason;
  const same = SKILLS.filter(([n]) => n === name);
  if (row.kind !== "skill" || same.length < 2) return null;
  if (!body.source) return `${same.length} skills are named '${name}'; pick which one to run.`;
  if (!same.some(([, , folder]) => `${folder}${name}` === body.source)) {
    return `No skill named '${name}' at that source.`;
  }
  return null;
}

function answer(row, body, { json, res, emit, newId }) {
  const { name, args = "" } = body;
  if (row.kind === "session") {
    if (name === "model") {
      if (!args.trim()) return json(res, 400, { error: "Say which model: /model sonnet" });
      return json(res, 200, { text: `Model set to ${args.trim()}.` });
    }
    const help = `Commands: ${SESSION.map(([n]) => `/${n}`).join(", ")}`;
    return json(res, 200, { text: name === "help" ? help : READOUTS[name] });
  }
  const id = newId("m");
  const text = `/${name} ${args}`.trim();
  emit("message", { id, role: "you", kind: "chat", at: new Date().toISOString(), text });
  setTimeout(
    () => emit("delivery", { id: newId("d"), messageId: id, status: "sent" }),
    SENT_AFTER_MS,
  );
  return json(res, 202, { id });
}

/** The command routes; false when the route isn't one of them. */
export async function handleCommands(req, res, url, ctx) {
  if (await handleSkills(req, res, url, ctx)) return true;
  const { json, readJson, emit, newId, args } = ctx;
  if (url.pathname === "/api/agent/commands" && req.method === "GET") {
    if (args["commands-fail"]) {
      json(res, 502, { error: "the sessions daemon isn't answering" });
      return true;
    }
    if (args["commands-slow"]) await new Promise((done) => setTimeout(done, SLOW_MS));
    json(res, 200, { commands: rows(args) });
    return true;
  }
  if (url.pathname !== "/api/agent/command" || req.method !== "POST") return false;
  const body = await readJson(req);
  if (typeof body.agent !== "string" || typeof body.name !== "string") {
    json(res, 400, { error: "agent and name are needed" });
    return true;
  }
  const row = rows(args).find((r) => r.name === body.name);
  const refused = refusal(row, body.name, body);
  if (refused) json(res, 400, { error: refused });
  else answer(row, body, { json, res, emit, newId });
  return true;
}
