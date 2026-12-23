// Stops Claude Code acting on text the page itself puts in a message to an agent: chat-box
// starters (an invite title, a contact's name, a task name) and the setup and update
// hand-offs. It expands `@path` (attaches the file), `@agent-x` and `ultrathink` (raises the
// effort) anywhere in a prompt, so their first character goes in as its \uXXXX escape.
// `ultracode` is sealed too, as a precaution: no effect of it was measured. Covers the same
// prompt triggers as packages/untrusted's safe_json.
import { escapeUnits } from "./actionLabels";

const PROMPT_TRIGGER = /@|u(?=ltra(?:think|code))/gi;

/**
 * @param text Text someone other than the owner wrote.
 * @returns `text` with every `@`, and the u of ultrathink and ultracode, as `\uXXXX`.
 */
export function sealPrompt(text: string): string {
  return text.replace(PROMPT_TRIGGER, escapeUnits);
}
