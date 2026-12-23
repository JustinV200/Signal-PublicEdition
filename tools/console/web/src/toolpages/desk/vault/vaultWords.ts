// The Vault page's words, pure: the tab, a login's tag, its reason and policy words, and the
// summary line (which always says that usernames and passwords never show here).
import type { MarkShape } from "../../../ui";
import type { LastFill, VaultView } from "./parse";

const NEVER_SHOWN = "usernames and passwords never show here";
const FILLED = "filled";
const DENIED = "denied";

const count = (n: number, noun: string) => `${n} ${noun}${n === 1 ? "" : "s"}`;
const fillsWords = (n: number) => `${n} ${n === 1 ? "fill" : "fills"} today`;

/** The tab's words: `2 fills today`, else "" (nothing to say). */
export function vaultTabWords(view: VaultView): string {
  return view.fillsToday > 0 ? fillsWords(view.fillsToday) : "";
}

/** `origin mismatch`, `locked`, `no fields`: a refused fill's reason. */
export function reasonWords(result: string): string {
  return result.replace(/_/g, " ");
}

/** The mark and word for a login's last fill; `reason` is set only for a refused one. */
export function loginLook(fill: LastFill | null): {
  shape: MarkShape;
  word: string;
  reason: string | null;
} {
  if (!fill) return { shape: "ring", word: "never filled", reason: null };
  if (fill.result === FILLED) return { shape: "check", word: "last filled", reason: null };
  if (fill.result === DENIED) return { shape: "cross", word: "last denied", reason: null };
  return { shape: "cross", word: "last refused", reason: reasonWords(fill.result) };
}

/** `fills without the dialog (policy never)` or `asks before each fill`. */
export function policyWords(isNeverConfirm: boolean): string {
  return isNeverConfirm ? "fills without the dialog (policy never)" : "asks before each fill";
}

/** `3 logins · 2 fills today · 1 refused · usernames and passwords never show here`. */
export function summaryWords(view: VaultView): string {
  const parts = [count(view.logins.length, "login"), fillsWords(view.fillsToday)];
  if (view.refusedToday > 0) parts.push(`${view.refusedToday} refused`);
  return [...parts, NEVER_SHOWN].join(" · ");
}
