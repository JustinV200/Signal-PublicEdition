// Whether a conversation waits on its agent's first word, and what to say while
// it does. Pure; `agents`' `ThinkingLine` reads it. Known limit: web messages
// carry no turn id, so after a queued send the earlier turn's reply row ends the
// radar, and the queued turn itself then shows only `writing…` once it streams
// (same for a Stop & send's interrupted reply).
import type { AgentState } from "../../api";
import { toMs } from "../../time";
import type { LocalMessage } from "../types";

/** `thinking`: waiting on the agent's first word. `queued`: the daemon put the send behind a running turn. */
export type ThinkingPhase = "none" | "thinking" | "queued";

/** How long after a send an idle agent still counts as about to start: the tree's `working` can trail the delivery. */
export const THINKING_IDLE_GRACE_MS = 15_000;

const THINKING_WORDS = "Thinking…";

// The head's Start / Restart, the approval card or the question says what is going on.
const SAYS_ITSELF: ReadonlySet<AgentState> = new Set([
  "stopped",
  "error",
  "awaiting_permission",
  "asking",
]);

export interface ThinkingInput {
  /** The conversation's newest row: the owner's send, or whatever came after it; undefined when empty. */
  last: LocalMessage | undefined;
  /** Epoch ms (page clock) each of the agent's live streams started. */
  streamStarts: readonly number[];
  /** The agent's state from the tree; null before a tree. */
  agentState: AgentState | null;
  /** Epoch ms now. */
  now: number;
}

/** Which radar words, if any, the conversation shows right now. */
export function thinkingPhase({
  last,
  streamStarts,
  agentState,
  now,
}: ThinkingInput): ThinkingPhase {
  // A reply, note or action row is newest: answered, or something else says it.
  if (!last || last.role !== "you" || last.kind !== "chat") return "none";
  // The row's `failed: <why>` + Retry replaces the radar in words.
  if (last.delivery === "failed") return "none";
  if (agentState && SAYS_ITSELF.has(agentState)) return "none";
  const sentAt = toMs(last.at);
  // A stream that started before the send is an earlier turn's and doesn't count.
  // shortcut: compares the page's clock (stream start) with the row's time, which is the server's once its echo lands; a phone clock behind the server's by more than the wait keeps the radar up until the finished reply lands. Upgrade if the stream events ever carry the turn's message id.
  if (streamStarts.some((start) => start >= sentAt)) return "none";
  // A reload replays an old unanswered send; with the agent idle it isn't thinking.
  // And a turn that ended with no text can't leave the radar up for good.
  const isFresh = last.delivery === "sending" || now - sentAt < THINKING_IDLE_GRACE_MS;
  if (agentState !== "working" && !isFresh) return "none";
  return last.delivery === "queued" ? "queued" : "thinking";
}

/** The radar's words for `phase` (never "none"), naming `agentName` when queued. */
export function thinkingWords(phase: Exclude<ThinkingPhase, "none">, agentName: string): string {
  return phase === "queued" ? `Queued: ${agentName} is busy` : THINKING_WORDS;
}
