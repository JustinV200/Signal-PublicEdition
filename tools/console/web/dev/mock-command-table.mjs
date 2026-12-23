// The mock's agent command table: session commands and prompt commands. One list for the
// / menu (mock-commands.mjs) and the import refusals (skills/mock-skills.mjs), as the real
// route reads one command list.
export const SESSION = [
  ["clear", "Start a fresh conversation, carrying on from a handoff doc", ["reset", "new"]],
  ["compact", "Free up context by summarising the conversation so far", []],
  ["model", "Switch the agent's model", []],
  ["stop", "Stop the running turn", []],
  ["context", "Show how full the agent's context is", []],
  ["cost", "Show what the agent's session has cost", ["usage"]],
  ["help", "List the commands", []],
];
export const PROMPTS = [
  ["review", "Review a pull request"],
  ["init", "Initialize a new CLAUDE.md file"],
];

/** Every command name, which an imported skill may not take. */
export const COMMAND_NAMES = [...SESSION.map(([n]) => n), ...PROMPTS.map(([n]) => n)];
