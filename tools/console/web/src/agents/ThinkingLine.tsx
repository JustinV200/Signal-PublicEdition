// The radar under a conversation from the owner's send until the agent's first
// streamed word or reply (an error's row says it instead). Says `Thinking…`, or
// `Queued: <agent> is busy` when the daemon queued the send. Home's log, the
// phone's Chat and a tool page's reply panel use it; `state`'s
// `thinkingPhase` holds the rule.
import {
  agentLabel,
  findAgent,
  streamsFor,
  thinkingPhase,
  thinkingWords,
  useStore,
} from "../state";
import type { LocalMessage } from "../state";
import { useTicker } from "../time";
import { RadarSpinner } from "../ui";
import styles from "./agents.module.css";

// Re-reads the clock once a second, so an idle agent's grace can run out with no event.
const TICK_MS = 1000;

interface ThinkingLineProps {
  /** The conversation's newest row (the owner's send, or whatever came after it). */
  last: LocalMessage | undefined;
  /** The agent the send went to; null is main. */
  agentId: string | null;
}

/** The radar and its words while the agent hasn't started answering; nothing otherwise. */
export function ThinkingLine({ last, agentId }: ThinkingLineProps) {
  const { state } = useStore();
  const { agents } = state;
  const now = useTicker(TICK_MS);
  const node = findAgent(agents.tree, agentId ?? agents.tree?.main?.id ?? null);
  const phase = thinkingPhase({
    last,
    streamStarts: streamsFor(agents, agentId).map((stream) => stream.startedAt),
    agentState: node?.state ?? null,
    now,
  });
  if (phase === "none") return null;
  return (
    <RadarSpinner label={thinkingWords(phase, agentLabel(node))} className={styles.thinking} />
  );
}
