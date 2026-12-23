// The agents slice of the store (spec 7.1-7.4, 7.16): the daemon's agent
// tree, whether the daemon answers, full auto, throttled mode, replies still streaming, approvals waiting for an answer,
// and which agent the composer sends to.
import type { AgentTree, Approval, ThrottledMode } from "../../api";

/** A reply part still being written: its text so far, keyed on `agent|messageId|part`. */
export interface LiveStream {
  key: string;
  agent: string;
  text: string;
  /** Epoch ms its first text arrived, for its place in the chat. */
  startedAt: number;
}

export interface AgentsState {
  /** Null until the first `tree` event. */
  tree: AgentTree | null;
  fullAuto: boolean;
  /** Throttled mode; null before any word, or when the daemon is too old to know it. */
  throttled: ThrottledMode | null;
  /** The sessions daemon answers the console (the bridge's `daemon` event); null before any word. */
  daemonUp: boolean | null;
  /** Parts mid-reply, by stream key; a finished `message` replaces and removes one. */
  streams: Readonly<Record<string, LiveStream>>;
  /** Waiting approvals, oldest first. */
  approvals: readonly Approval[];
  /** The agent the composer sends to and the chat shows; null is main. */
  target: string | null;
}
