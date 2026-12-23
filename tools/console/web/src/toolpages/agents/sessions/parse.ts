// Parses the sessions provider's JSON (`view` and `advanced`) at the page's boundary.
// The live tree comes over SSE; this is only what the SSE tree leaves out (worktree, next
// step, pending approval, update time). Every field is untrusted until it passes a check
// here, and a missing or odd one reads as empty rather than throwing.
import { isDict, numberOrNull, stringOr } from "../../../api";

/** What the daemon's `tree` op says about one agent that the SSE tree drops. */
export interface AgentDetails {
  /** Full path; shown only as the tooltip of the folder name. */
  worktree: string | null;
  worktreeFolder: string | null;
  /** The manager's own next step ("" when it has none). */
  nextStep: string;
  /** The tool call it is waiting on, e.g. `Bash`; null when none. */
  pendingApproval: string | null;
  updatedAt: string | null;
}

/** The sessions page's `advanced` data. */
export interface SessionsAdvancedData {
  onRecord: number;
  live: number;
  worktrees: string;
  /** The context-handoff percent; null when it couldn't be read. */
  handoffPct: number | null;
}

/** The `view` JSON as details by agent id; empty when it isn't the expected object. */
export function parseSessionsRead(raw: unknown): Map<string, AgentDetails> {
  const details = new Map<string, AgentDetails>();
  const agents = isDict(raw) && isDict(raw.agents) ? raw.agents : {};
  for (const [id, entry] of Object.entries(agents)) {
    if (!isDict(entry)) continue;
    details.set(id, {
      worktree: stringOr(entry.worktree, null),
      worktreeFolder: stringOr(entry.worktree_folder, null),
      nextStep: stringOr(entry.next_step, ""),
      pendingApproval: stringOr(entry.pending_approval, null),
      updatedAt: stringOr(entry.updated_at, null),
    });
  }
  return details;
}

/** The `advanced` JSON; null when there is none (not read yet, or not an object). */
export function parseSessionsAdvanced(raw: unknown): SessionsAdvancedData | null {
  if (!isDict(raw)) return null;
  return {
    onRecord: numberOrNull(raw.on_record) ?? 0,
    live: numberOrNull(raw.live) ?? 0,
    worktrees: stringOr(raw.worktrees, ".claude/worktrees"),
    handoffPct: numberOrNull(raw.handoff_pct),
  };
}
