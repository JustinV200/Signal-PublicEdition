// The status words after a tab's name (ds1 3.3): Home's `1 needs you` (waiting
// approvals, plus agents waiting on you that have no card yet, plus open
// questions, plus the brief's open waits), else `2 new`
// (the tree's unread messages, summed: the same numbers as the rows' badges); Settings' `1 needs a
// look` while a console check isn't OK. Words, never a colour. Home's needs-you
// words alone are exported, because they stay on screen under 720px.
import { openQuestions, treeUnreadTotal } from "../../state";
import type { AppState } from "../../state";
import { needsYouWords, newWords } from "../../status";

/**
 * How many things wait on the owner: approval cards, agents waiting on you without one, and
 * open questions, plus `briefCount`, the brief's open waits (Needs you). (A question's asker shows `asking`, not `awaiting_permission`, so none counts
 * twice.)
 */
function needsYouCount({ agents, questions }: AppState, now: number, briefCount: number): number {
  const tree = agents.tree;
  const nodes = tree ? [...(tree.main ? [tree.main] : []), ...tree.managers] : [];
  const asking = new Set(agents.approvals.map((approval) => approval.agent));
  const waitingWithoutCard = nodes.filter(
    (node) => node.state === "awaiting_permission" && !asking.has(node.id),
  );
  const open = openQuestions(questions, now).length;
  return agents.approvals.length + waitingWithoutCard.length + open + briefCount;
}

/**
 * `1 needs you` while anything waits, else null. `now` is epoch ms (a timed-out question doesn't
 * count); `briefCount` adds the brief's waits from the Needs you feed.
 */
export function homeNeedsYouWords(state: AppState, now: number, briefCount = 0): string | null {
  return needsYouWords(needsYouCount(state, now, briefCount));
}

/**
 * Home's words: needs you first, else the tree's unread messages; null for none. `now` is epoch ms; a question
 * past the daemon's timeout no longer counts, matching the dock.
 */
export function homeTabWords(state: AppState, now: number, briefCount = 0): string | null {
  return homeNeedsYouWords(state, now, briefCount) ?? newWords(treeUnreadTotal(state.agents.tree));
}

/** Settings' words: `1 needs a look` while console checks aren't OK; null for none. */
export function settingsTabWords(state: AppState): string | null {
  const count = (state.health.checks ?? []).filter((check) => check.level !== "ok").length;
  if (count === 0) return null;
  return count === 1 ? "1 needs a look" : `${count} need a look`;
}
