// The words of Home's Close confirms and their results (pure, so they are tested without a
// page). A close stops the manager and its subagents, ends its open waits and takes it off the
// tree; its worktree and branch always stay, and the question says what is left behind.
import type { CloseCheck } from "../../../../api";

/** The most names the all-inactive question lists for unlanded commits before `and N more`. */
const MAX_NAMED = 3;

const plural = (count: number, one: string, many = `${one}s`) =>
  `${count} ${count === 1 ? one : many}`;

/** `it stays` for one commit, `they stay` for more. */
const stays = (commits: number) => (commits === 1 ? "it stays" : "they stay");

/** What a failed check adds: the owner is still asked, but told what wasn't looked at. */
export const CHECK_FAILED = "I couldn't check its worktree for unlanded commits.";

/** What closing a named manager costs: its lasting chat. */
export const NAMED_ENDS = "This ends its chat. Opening it again from Settings starts a new one.";

/**
 * The confirm for closing one manager.
 *
 * @param check What the server found; null when the check failed (it still asks).
 * @param name The manager's name.
 * @param isNamed It is one of the owner's named managers.
 */
export function closeQuestion(check: CloseCheck | null, name: string, isNamed = false): string {
  const words = closeBody(check, name);
  return isNamed ? `${words} ${NAMED_ENDS}` : words;
}

function closeBody(check: CloseCheck | null, name: string): string {
  if (check === null) return `Stop ${name}? ${CHECK_FAILED}`;
  const running = check.subagentsRunning;
  const parts = [
    running > 0 ? `Stop ${name} and its ${plural(running, "subagent")}?` : `Stop ${name}?`,
  ];
  if (check.hasWorktree) parts.push("Uncommitted work in its worktree stays on disk.");
  if (check.unlandedCommits !== null && check.unlandedCommits > 0)
    parts.push(
      `${check.branch ?? "Its branch"} has ${plural(check.unlandedCommits, "commit")} not landed on ${check.target ?? "the default branch"}; ${stays(check.unlandedCommits)} on the branch.`,
    );
  if (check.waits > 0)
    parts.push(`Its ${plural(check.waits, "open wait")} end${check.waits === 1 ? "s" : ""}.`);
  return parts.join(" ");
}

/** The names with unlanded commits, as the all-inactive question words them. */
function unlandedWords(checks: readonly CloseCheck[]): string {
  const unlanded = checks.filter((check) => (check.unlandedCommits ?? 0) > 0);
  const named = unlanded
    .slice(0, MAX_NAMED)
    .map(
      (check) =>
        `${check.name} has ${plural(check.unlandedCommits ?? 0, "commit")} not landed; ${stays(check.unlandedCommits ?? 0)} on its branch.`,
    );
  const rest = unlanded.length - MAX_NAMED;
  return [...named, ...(rest > 0 ? [`${rest} more have unlanded commits.`] : [])].join(" ");
}

/**
 * The confirm for Close all inactive.
 *
 * @param checks What the server found for each inactive, unpinned manager (a failed check is
 *   passed as an empty one with `failedCount` raised, so the count here is still right).
 * @param pinnedSkipped The names of inactive managers that stay because they are pinned.
 * @param failedCount How many of `checks` are stand-ins for a check that failed.
 * @param namedNames The names among `checks` that are named managers.
 */
export function closeAllQuestion(
  checks: readonly CloseCheck[],
  pinnedSkipped: readonly string[],
  failedCount = 0,
  namedNames: readonly string[] = [],
): string {
  const count = checks.length;
  const parts = [count === 1 ? `Close ${checks[0].name}?` : `Close ${count} inactive managers?`];
  if (checks.some((check) => check.hasWorktree))
    parts.push(
      `Uncommitted work in ${count === 1 ? "its worktree" : "their worktrees"} stays on disk.`,
    );
  const unlanded = unlandedWords(checks);
  if (unlanded) parts.push(unlanded);
  const waits = checks.reduce((sum, check) => sum + check.waits, 0);
  if (waits > 0)
    parts.push(
      `${count === 1 ? "Its" : "Their"} ${plural(waits, "open wait")} end${waits === 1 ? "s" : ""}.`,
    );
  if (failedCount > 0)
    parts.push(`I couldn't check ${plural(failedCount, "worktree")} for unlanded commits.`);
  if (namedNames.length > 0)
    parts.push(
      namedNames.length === 1
        ? `Closing ${namedNames[0]} ends its chat. Opening it again from Settings starts a new one.`
        : `Closing ${namedNames.join(", ")} ends their chats. Opening them again from Settings starts new ones.`,
    );
  if (pinnedSkipped.length > 0) parts.push(`Pinned managers stay: ${pinnedSkipped.join(", ")}.`);
  return parts.join(" ");
}

/**
 * The line after a close: `Closed 3 managers.` and, for each one kept, `Kept Weekly plan: it's
 * active again.` Empty when nothing was closed or kept.
 *
 * @param skipped The kept ones, with the manager's name looked up by the caller.
 */
export function closeResultWords(
  removedCount: number,
  skipped: readonly { name: string; reason: string }[],
): string {
  const closed = removedCount > 0 ? [`Closed ${plural(removedCount, "manager")}.`] : [];
  // A reason from the daemon may already end in a full stop.
  const kept = skipped.map((row) => `Kept ${row.name}: ${row.reason.replace(/\.+$/, "")}.`);
  return [...closed, ...kept].join(" ");
}
