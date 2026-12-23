// The Vault page's four requests (add, edit, password, remove) and the reply parse. The server
// answers 200 with `{ok, reason, words, id, name}` for every answer the vault gave, so a refusal
// is words, not an error. Bodies carry page fields only: never a username or password.
import { isDict, postToolAction, stringOr } from "../../../../api";

export type VaultActionKind = "add" | "edit" | "password" | "remove";

/** What the page shows after an action. */
export interface VaultOutcome {
  ok: boolean;
  words: string;
}

const UNREADABLE: VaultOutcome = {
  ok: false,
  words: "The console sent an answer this page can't read.",
};
const WINDOW = "Waiting for you in the vault window on this PC";
const DIALOG = "Waiting for your Allow in the vault's dialog on this PC, then Windows Hello.";

/** The line shown while the vault's window or dialog is open. */
export const PENDING_WORDS: Record<VaultActionKind, string> = {
  add: `${WINDOW}: type the username and password there, then Save.`,
  password: `${WINDOW}: type the new password there, then Save.`,
  edit: DIALOG,
  remove: DIALOG,
};

/** One reply, read at the boundary. */
export function parseVaultOutcome(raw: unknown): VaultOutcome {
  if (!isDict(raw) || typeof raw.ok !== "boolean") return UNREADABLE;
  const words = stringOr(raw.words, "");
  return words === "" ? UNREADABLE : { ok: raw.ok, words };
}

/** Posts one action; a failed request reads as its words, never a throw. */
export async function runVaultAction(kind: VaultActionKind, body: object): Promise<VaultOutcome> {
  try {
    return parseVaultOutcome(await postToolAction(`/api/tools/vault/${kind}`, body));
  } catch (error) {
    return { ok: false, words: error instanceof Error ? error.message : String(error) };
  }
}
