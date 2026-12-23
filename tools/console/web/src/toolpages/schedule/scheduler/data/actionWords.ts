// What an item does and who made it, in the Scheduler page's words (ds7 2.2 line 3):
// `prompt to Main`, `start a manager (opus)`, `made by you`. Agent names come from the store's
// tree (the server has none), so `nameOf` is made from it here. Pure.
import type { AgentTree } from "../../../../api";

/** An agent id to its name for display. */
export type NameOf = (id: string) => string;

const MAIN_WORD = "Main";
const MAIN_ID = "main";
const OWNER_PAGE = "page";
const OWNER_MAIN = "main";
const AGENT_PREFIX = "agent:";

/** `nameOf` for `tree`: Main's id or `main` reads `Main`, a manager its name, anything else its id. */
export function nameOfTree(tree: AgentTree | null): NameOf {
  return (id) => {
    if (id === MAIN_ID || id === tree?.main?.id) return MAIN_WORD;
    return tree?.managers.find((node) => node.id === id)?.name ?? id;
  };
}

const text = (value: unknown): string => (typeof value === "string" ? value : "");

/** `phone and brief`, `phone, voice and brief`: the channels a notify action uses. */
function channelWords(channels: unknown): string {
  const names = Array.isArray(channels) ? channels.filter((c) => typeof c === "string") : [];
  if (names.length <= 1) return names.join("");
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

/** The words for an item's action (`prompt to Main`, `run the allowed command X`...). */
export function actionWords(action: Record<string, unknown>, nameOf: NameOf): string {
  switch (action.kind) {
    case "prompt_main":
      return "prompt to Main";
    case "start_manager":
      return action.model ? `start a manager (${text(action.model)})` : "start a manager";
    case "run_skill":
      return `run the ${text(action.name)} skill`;
    case "tool_command":
      return `run the allowed command ${text(action.command)}`;
    case "notify": {
      const base = `notify by ${channelWords(action.channels)}`;
      return action.hand_to_main === true ? `${base}, and hand the event to Main` : base;
    }
    case "message_agent":
      return `message ${nameOf(text(action.agent))}`;
    default:
      return text(action.kind);
  }
}

/** `made by you` (the page), `made by Main`, `made by <agent name>`; null when unknown or empty. */
export function madeByWords(createdBy: string, nameOf: NameOf): string | null {
  if (createdBy === "") return null;
  if (createdBy === OWNER_PAGE) return "made by you";
  if (createdBy === OWNER_MAIN) return `made by ${MAIN_WORD}`;
  if (createdBy.startsWith(AGENT_PREFIX))
    return `made by ${nameOf(createdBy.slice(AGENT_PREFIX.length))}`;
  return `made by ${createdBy}`;
}
