// A manager as a task, worked out on the client from its live tree node the way the
// daemon's `derive_tasks` does (tools/sessions .../daemon/tasks/derive.py:81-91): the
// page reads the SSE tree, not the 12 s `tasks` mirror, so a row never lags the tree
// beside it. Pure; the page's tab words and the view both use it.
import type { AgentNode, AgentTree, Approval } from "../../../api";
import { toolWords } from "../../../agents";
import type { MarkShape } from "../../../ui";
import type { EventsData } from "../../frame";
import { parseSessionsRead } from "./parse";
import type { AgentDetails } from "./parse";

/** A task's status, as `derive_tasks` names it. */
export type TaskStatus = "needs_you" | "building" | "review" | "queued" | "done";

/** The groups' order on the page. */
export const GROUP_ORDER: readonly TaskStatus[] = [
  "needs_you",
  "building",
  "review",
  "queued",
  "done",
];

/** How a status is worded: the group heading, the row's tag word and its mark. */
export const TASK_LOOKS: Record<TaskStatus, { heading: string; word: string; mark: MarkShape }> = {
  needs_you: { heading: "Needs you", word: "needs you", mark: "diamond" },
  building: { heading: "Working", word: "building", mark: "triangle" },
  review: { heading: "Review", word: "review", mark: "ring" },
  queued: { heading: "Queued", word: "queued", mark: "square" },
  done: { heading: "Done", word: "done", mark: "check" },
};

const DONE_PCT = 100;

/** One manager as a task. */
export interface DerivedTask {
  node: AgentNode;
  details: AgentDetails | null;
  status: TaskStatus;
  /** What the owner has to do, for `needs_you`; "" otherwise. */
  you: string;
  /** The line after `next:`: the daemon's next step, else the agent's task; "" when neither. */
  next: string;
  /** Percent the agent last reported (0 when none). */
  pct: number;
}

/** The tasks of one status, in tree order. */
export interface TaskGroup {
  status: TaskStatus;
  tasks: DerivedTask[];
}

/** The status and, for `needs_you`, the owner's words; the order is derive.py's. */
function statusOf(
  node: AgentNode,
  approvals: readonly Approval[],
  details: AgentDetails | null,
  pct: number,
): { status: TaskStatus; you: string } {
  const card = approvals.find((approval) => approval.agent === node.id);
  if (card) return { status: "needs_you", you: `Approve or deny: ${toolWords(card.tool)}` };
  if (details?.pendingApproval) {
    return { status: "needs_you", you: `Approve or deny: ${toolWords(details.pendingApproval)}` };
  }
  if (node.state === "awaiting_permission") {
    return { status: "needs_you", you: "Approve or deny its request" };
  }
  if (node.state === "asking") return { status: "needs_you", you: "Answer its question" };
  if (node.state === "error" && !node.waitsTurn) {
    return { status: "needs_you", you: `Failed, look at it: ${node.error || "no reason"}` };
  }
  // Throttled mode holds its next turn: not reviewed, done or failed, whatever its last one was.
  if (node.waitsTurn) return { status: "queued", you: "" };
  if (pct >= DONE_PCT) return { status: "done", you: "" };
  if (node.state === "working") return { status: "building", you: "" };
  return { status: node.state === "idle" ? "review" : "queued", you: "" };
}

/**
 * One manager as a task.
 *
 * @param node The manager's live tree node.
 * @param approvals The store's waiting approvals.
 * @param details What the provider reports for it (the SSE tree drops these); null when unread.
 */
export function deriveTask(
  node: AgentNode,
  approvals: readonly Approval[],
  details: AgentDetails | null,
): DerivedTask {
  const pct = node.progressPct ?? 0;
  const { status, you } = statusOf(node, approvals, details, pct);
  return { node, details, status, you, next: details?.nextStep || node.task, pct };
}

/** The managers as tasks, grouped in `GROUP_ORDER`; a group with no task is left out. */
export function groupTasks(
  tree: AgentTree | null,
  approvals: readonly Approval[],
  details: ReadonlyMap<string, AgentDetails>,
): TaskGroup[] {
  const tasks = (tree?.managers ?? []).map((node) =>
    deriveTask(node, approvals, details.get(node.id) ?? null),
  );
  return GROUP_ORDER.map((status) => ({
    status,
    tasks: tasks.filter((task) => task.status === status),
  })).filter((group) => group.tasks.length > 0);
}

/** `1 needs you · 2 working · 1 review`: each group's count in its heading's words, zeros dropped. */
export function summaryLine(groups: readonly TaskGroup[]): string {
  return groups
    .map(({ status, tasks }) => `${tasks.length} ${TASK_LOOKS[status].heading.toLowerCase()}`)
    .join(" · ");
}

/** The tab's words: `1 needs you`, else `2 working`, else "". */
export function sessionsTabWords(data: EventsData): string {
  const groups = groupTasks(
    data.app.agents.tree,
    data.app.agents.approvals,
    parseSessionsRead(data.read),
  );
  for (const status of ["needs_you", "building"] as const) {
    const count = groups.find((group) => group.status === status)?.tasks.length ?? 0;
    if (count > 0) return `${count} ${status === "needs_you" ? "needs you" : "working"}`;
  }
  return "";
}
