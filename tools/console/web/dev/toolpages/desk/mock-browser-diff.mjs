// The mock's copy of the tool's rules diff (plan m2-browser-policy decisions 2 and the words
// table): which changes let the browser do more, and each change in the tool's words. The mock
// asks (shows its "dialog") only when `isLooser` says so, as the real tool does.
const CATEGORY_WORDS = { purchase: "purchases", send: "sends", delete: "deletes" };
const added = (before, after) => after.filter((x) => !before.includes(x));
const removed = (before, after) => before.filter((x) => !after.includes(x));

/** One `{words, looser}` per change from `old` to `next`. */
export function changeLines(old, next) {
  const lines = [];
  const add = (words, looser) => lines.push({ words, looser });
  if (old.allow_all !== next.allow_all) {
    add(
      next.allow_all
        ? "Site access: all sites except ones you block (every visit is logged)"
        : "Site access: only sites you allow",
      next.allow_all,
    );
  }
  for (const x of removed(old.allow, next.allow)) add(`Stop allowing site: ${x}`, false);
  for (const x of added(old.allow, next.allow)) add(`Allow site: ${x}`, true);
  for (const x of removed(old.deny, next.deny)) add(`Unblock site: ${x}`, true);
  for (const x of added(old.deny, next.deny)) add(`Block site: ${x}`, false);
  for (const x of removed(old.always_confirm, next.always_confirm))
    add(`Stop asking before: ${CATEGORY_WORDS[x] ?? x}`, true);
  for (const x of added(old.always_confirm, next.always_confirm))
    add(`Ask before: ${CATEGORY_WORDS[x] ?? x}`, false);
  for (const x of removed(old.patterns, next.patterns)) add(`Remove ask pattern: ${x}`, true);
  for (const x of added(old.patterns, next.patterns)) add(`Add ask pattern: ${x}`, false);
  for (const x of removed(old.no_confirm_origins, next.no_confirm_origins))
    add(`Ask again before Enter sends on: ${x}`, false);
  for (const x of added(old.no_confirm_origins, next.no_confirm_origins))
    add(`Enter sends without asking on: ${x}`, true);
  if (old.confirm_timeout_s !== next.confirm_timeout_s) {
    add(
      `Unanswered dialogs count as Deny after ${next.confirm_timeout_s} s (was ${old.confirm_timeout_s} s)`,
      false,
    );
  }
  return lines;
}

/** True when any change from `old` to `next` lets the browser do more. */
export const isLooser = (old, next) => changeLines(old, next).some((line) => line.looser);
