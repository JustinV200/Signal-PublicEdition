// The words and counters behind other people's lines: where a long text folds, which @names are
// yours, how a time reads and how long replies may still take to format. Part of rooms/said.
import { formatClock, formatWhen, isSameDay, toMs } from "../../time";
import { visibleText } from "../../ui";

/** A text folds past this many line breaks or characters, whichever comes first. */
const FOLD_BREAKS = 40;
const FOLD_CHARACTERS = 4000;

/** Where to cut `text` when folded, or null when it is short enough. Never inside an emoji. */
export function foldAt(text: string): number | null {
  // `visibleText` stops at a whole character; a spelled-out mark counts as what it draws.
  let cut = visibleText(text, { budget: FOLD_CHARACTERS }).to;
  let at = -1;
  for (let breaks = 0; breaks <= FOLD_BREAKS; breaks++) {
    at = text.indexOf("\n", at + 1);
    if (at < 0 || at >= cut) break;
    if (breaks === FOLD_BREAKS) cut = at;
  }
  return cut < text.length ? cut : null;
}

// As the daemon's chat/mentions.py, which drops joiners before it matches: they are stepped over
// here, so the source text stays whole. A token followed by a stacked mark is left as plain text,
// or splitting there would restart the count of marks that `proseText` spells out. The lookahead
// refuses a name character too, or the match would back off one letter and light up a shorter name.
const TOKEN =
  /(?<![\p{L}\p{N}_@][\u200C\u200D]*)@(?:[\u200C\u200D]*[\p{L}\p{N}_.-])+(?![\u200C\u200D]*[\p{M}\p{L}\p{N}_.-])/gu;
const JOINERS = /[\u200C\u200D]/g;
const TRAILING = /(?:[.-][\u200C\u200D]*)+$/;
const MAX_NAME = 64;

export interface MentionPart {
  text: string;
  isMention: boolean;
}

/** `text` in pieces that join back into it, each @name that means you on its own. */
export function mentionParts(text: string, yourLabels: readonly string[]): MentionPart[] {
  const labels = new Set(yourLabels.map((label) => label.toLowerCase()));
  const parts: MentionPart[] = [];
  let done = 0;
  for (const match of text.matchAll(TOKEN)) {
    const token = match[0].replace(TRAILING, "");
    const name = token.slice(1).replace(JOINERS, "");
    if (name.length > MAX_NAME || !labels.has(name.toLowerCase())) continue;
    if (match.index > done) parts.push({ text: text.slice(done, match.index), isMention: false });
    parts.push({ text: token, isMention: true });
    done = match.index + token.length;
  }
  if (done < text.length) parts.push({ text: text.slice(done), isMention: false });
  return parts;
}

/** A weekday says enough about a past time this recent. */
const WEEKDAY_MAX_AGE_MS = 6 * 24 * 60 * 60 * 1000;

/**
 * A time as words: `14:02` today, `Mon 14:02` this past week, else `15 Dec` (a day ahead of
 * today with its clock), with the year when it isn't this one. Never an age like `just now`:
 * the sender chose the time.
 */
export function saidWhen(at: string, now: number): string {
  const ms = toMs(at);
  if (ms === 0) return "time unknown";
  if (isSameDay(ms, now)) return formatClock(ms);
  const isAhead = ms > now;
  if (!isAhead && now - ms < WEEKDAY_MAX_AGE_MS) return formatWhen(ms, now);
  const date = new Date(ms);
  const isThisYear = date.getFullYear() === new Date(now).getFullYear();
  const day = date.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: isThisYear ? undefined : "numeric",
  });
  return isAhead ? `${day}, ${formatClock(ms)}` : day;
}

/** How long this thread's replies may still take to format. */
export interface FormatBudget {
  spentMs: number;
}

/** A parse this quick costs the budget nothing. */
const FREE_MS = 50;
const BUDGET_MS = 1000;

/** A budget with nothing spent; one per open thread. */
export function newFormatBudget(): FormatBudget {
  return { spentMs: 0 };
}

/** Counts one reply's parse of `ms` against the thread's budget. */
export function spend(budget: FormatBudget, ms: number): void {
  budget.spentMs += Math.max(0, ms - FREE_MS);
}

/** Whether replies not yet formatted are to show as plain text. */
export function isSpent(budget: FormatBudget): boolean {
  return budget.spentMs >= BUDGET_MS;
}
