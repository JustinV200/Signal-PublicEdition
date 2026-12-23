// Test fixture: the mock server's command rows (dev/mock-commands.mjs) as objects.
import type { AgentNode, CommandRow } from "../../../../src/api";

const REPO = "C:\\code\\Signal\\.claude\\skills\\";
const USER = "C:\\Users\\you\\.claude\\skills\\";
const PONYTAIL = "Lazy senior dev mode: the smallest change that fully solves the task.";

function command(name: string, description: string, kind: "session" | "prompt"): CommandRow {
  return {
    name,
    description,
    summary: "",
    summaryFromDescription: false,
    kind,
    supported: true,
    reason: "",
    aliases: [],
    source: null,
    path: null,
    unique: true,
  };
}

function skill(
  name: string,
  source: string,
  folder: string,
  description: string,
  unique = true,
): CommandRow {
  const row = command(name, description, "session");
  // security-review has no written summary: it shows its description's first sentence.
  const summaryFromDescription = name === "security-review";
  return {
    ...row,
    kind: "skill",
    summary: summaryFromDescription ? description : `Explains ${name}.`,
    summaryFromDescription,
    source,
    path: `${folder}${name}`,
    unique,
  };
}

export const ROWS: CommandRow[] = [
  command("clear", "Start a fresh conversation, carrying on from a handoff doc", "session"),
  command("compact", "Free up context by summarising the conversation so far", "session"),
  command("model", "Switch the agent's model", "session"),
  command("stop", "Stop the running turn", "session"),
  command("context", "Show how full the agent's context is", "session"),
  command("cost", "Show what the agent's session has cost", "session"),
  command("help", "List the commands", "session"),
  command("review", "Review a pull request", "prompt"),
  command("init", "Initialize a new CLAUDE.md file", "prompt"),
  skill("code-review", "repo", REPO, "Review the current diff for correctness bugs"),
  skill("ponytail", "repo", REPO, PONYTAIL, false),
  skill("ponytail", "user", USER, PONYTAIL, false),
  skill("security-review", "plugin claude-code@official", "C:\\p\\", "Review pending changes"),
  skill("skill-creator", "user", USER, "Create new skills and improve existing ones"),
  {
    ...skill("My_Skill", "user", USER, "A skill with a bad name"),
    supported: false,
    reason: "Names use a-z, 0-9 and - (1 to 64 characters).",
  },
];

/** A main agent in `state`. */
export function agentIn(state: AgentNode["state"]): AgentNode {
  const node = { id: "main-0001", role: "main", name: "main", state, isLive: true };
  return { ...node, model: "claude-opus-5-5" } as AgentNode;
}
