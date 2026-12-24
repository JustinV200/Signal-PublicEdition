// The words of a named manager's row and form. Pure.
import type { AgentNode, Catalog, NamedManager } from "../../../api";
import { missingPickWords, nameOf } from "../../../models/settings";

export const USUAL_MODEL = "The usual model for managers";
export const OWN_FOLDER = "Signal's own folder";
/** The server's limits (console `named_managers/fields.py`). */
export const MAX_NAME = 60;
export const MAX_INSTRUCTIONS = 8000;
// The count shows from here, so a short text isn't followed by a number.
const COUNT_FROM = 7000;

/** The row's model line; a model the form's list lacks says why, in the form's words. */
export function startsOnWords(
  model: string | null,
  catalog: Catalog | null,
  ceiling: string | null,
): string {
  if (model === null) return "Starts on the usual model for managers";
  return `Starts on ${nameOf(model, catalog)}${missingPickWords(model, catalog, ceiling)}`;
}

/**
 * The row's folder line. One that was opened may run in an older folder, which the page can't
 * see, so it says what the setup names for the next time.
 */
export function folderWords(repo: string | null, isOpened: boolean): string {
  if (isOpened) return `Folder when next opened: ${folderName(repo)}`;
  return repo === null ? OWN_FOLDER : `Folder: ${folderName(repo)}`;
}

/** The delete question; an agent that was opened stays on Home, and keeps running if it is. */
export function deleteQuestion(name: string, isOpened: boolean): string {
  const gone = `Delete ${name}? The setup and its instructions are gone for good.`;
  return isOpened
    ? `${gone} Its chat stays on Home until you close it, and one that's working keeps running. It loses the instructions with your next message.`
    : gone;
}

/** `Now on <label>` when its agent runs another model than the setup names; else null. */
export function nowOnWords(manager: NamedManager, node: AgentNode | null): string | null {
  if (!node?.model || node.model === manager.model) return null;
  return `Now on ${node.modelLabel ?? node.model}`;
}

/** The last part of a folder's path (either kind of slash). */
export function folderName(repo: string | null): string {
  if (repo === null) return OWN_FOLDER;
  return repo.split(/[\\/]/).filter(Boolean).pop() ?? repo;
}

export function firstLine(instructions: string): string {
  return instructions.trim().split("\n")[0]?.trim() || "No extra instructions";
}

/** The count line near and past the limit (in characters as the server counts them); else null. */
export function countWords(instructions: string): { words: string; isOver: boolean } | null {
  const count = [...instructions].length;
  if (count < COUNT_FROM) return null;
  const over = count - MAX_INSTRUCTIONS;
  const words = `${count} of ${MAX_INSTRUCTIONS} characters`;
  return over > 0
    ? { words: `${words}: ${over} too many.`, isOver: true }
    : { words: `${words}.`, isOver: false };
}
