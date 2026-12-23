// The model menu's words, and the two pure rules that pick what it lists. The reasons a choice
// is off are the daemon's own sentences; nothing here re-decides them.
import type { AgentNode, ModelMenu, ModelOption, SwitchHow } from "../../api";

/** How many models a group shows before `Show N more`. */
export const SHOWN_FIRST = 4;
/** The only names a subagent call takes, weakest first. */
export const SUBAGENT_MODELS = ["haiku", "sonnet", "opus", "fable"];
/** How long `Yes` ignores presses on the question that cuts a subagent off. */
export const RESTART_ARM_MS = 500;

/** Why a button is off while its agent moves to another source. */
export const SWITCHING_WORDS = "It's switching models.";

export const HOW_WORDS: Record<SwitchHow, string> = {
  live: "switches right away",
  restart: "restarts from notes",
};
export const NO_REASON = "No reason was kept for this one.";
export const TIER_LEGEND = "Tier 1 is the strongest.";
export const RUNNING_NOW = "Running now.";
export const CANT_MOVE_SUBAGENTS = "Its subagents can't be moved from here.";
/** The server's words for a daemon without the menu's ops; shown as they are. */
const NEWER_DAEMON = "This needs a newer sessions daemon.";
/** The console's words when the daemon took too long, so the switch may still happen. */
const NO_REPLY = "sent no usable reply";

/** The model in words: the daemon's label, else the stored name from an older daemon. */
export function modelText(node: Pick<AgentNode, "model" | "modelLabel">): string {
  return node.modelLabel ?? node.model ?? "model unknown";
}

/** The agent's name in a sentence. */
export function agentWords(node: Pick<AgentNode, "name" | "role">): string {
  return node.role === "main" ? "Main" : node.name;
}

export function tierWords(tier: number | null): string {
  return tier === null ? "No tier yet" : `Tier ${tier}`;
}

/** A row's second line: that it runs now, else why it's off, else a fact about it. */
export function factsOf(option: ModelOption): string | null {
  if (option.isCurrent) return RUNNING_NOW;
  return option.refused ?? option.note;
}

/** A reason without its full stop, so a sentence can go on after it. */
function bare(reason: string): string {
  return reason.replace(/\.+$/, "");
}

export function switchFailedWords(reason: string, label: string): string {
  if (reason.includes(NO_REPLY)) {
    return `The switch is taking long and may still happen. It was on ${label}; the agent's row shows the model it uses.`;
  }
  return `Couldn't switch: ${bare(reason)}. Still on ${label}.`;
}

export function readFailedWords(reason: string): string {
  return reason.startsWith(NEWER_DAEMON) ? reason : `Couldn't read the models: ${bare(reason)}.`;
}

export function askFailedWords(reason: string): string {
  return `Couldn't ask: ${bare(reason)}.`;
}

/** The first SHOWN_FIRST models and the current one, or all of them. */
export function shownOptions(options: ModelOption[], isAll: boolean): ModelOption[] {
  return isAll ? options : options.filter((option, i) => i < SHOWN_FIRST || option.isCurrent);
}

/**
 * The names a subagent can be asked to use: the four a call takes, less those its parent's menu
 * refuses. With none left, `reason` says why in the menu's words.
 */
export function subagentChoices(menu: ModelMenu): {
  choices: { value: string; label: string }[];
  reason: string | null;
} {
  const claude = menu.groups.find((group) => group.source === "claude");
  const whole = menu.refused ?? claude?.refused ?? null;
  const offered = SUBAGENT_MODELS.flatMap(
    (name) => claude?.options.find((option) => option.ref === name) ?? [],
  );
  const choices = whole
    ? []
    : offered
        .filter((option) => option.refused === null)
        .map((option) => ({ value: option.ref, label: option.label }));
  if (choices.length > 0) return { choices, reason: null };
  const reason = whole ?? offered.find((option) => option.refused)?.refused;
  return { choices, reason: reason ?? "No Claude model can be used for a subagent now." };
}

/** Whether a move to another source runs; a line about one that failed doesn't count. */
export function isSwitching(node: Pick<AgentNode, "modelSwitch"> | null): boolean {
  const state = node?.modelSwitch?.state;
  return state === "writing_notes" || state === "starting" || state === "returning";
}

/** What is asked before a move to another source. */
export function restartQuestion(node: Pick<AgentNode, "name" | "role">, label: string): string {
  return (
    `Restart ${agentWords(node)} on ${label}? It writes notes, then starts again from them. ` +
    "Its files and work stay. This conversation doesn't carry over, and commands it left " +
    "running in the background stop."
  );
}
