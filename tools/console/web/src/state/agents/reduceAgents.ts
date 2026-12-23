// The agents slice's transitions: pure functions of the slice and one event.
// Streamed text is keyed on the API message id and part, so the finished
// message (which carries the same key) replaces it with no duplicate; a late
// delta or a replayed `streaming` for a part that already finished is ignored.
import type { AgentEvent, AgentTree, StreamText } from "../../api";
import { streamKeyOf } from "../../api";
import type { AgentsState } from "./types";

export const initialAgents: AgentsState = {
  tree: null,
  fullAuto: false,
  throttled: null,
  daemonUp: null,
  streams: {},
  approvals: [],
  target: null,
};

/** True when the tree has an agent with this id. */
function hasAgent(tree: AgentTree, id: string): boolean {
  return tree.main?.id === id || tree.managers.some((node) => node.id === id);
}

/** Appends (`delta`) or replaces (`streaming`) a part's text. */
function applyStreamText(
  agents: AgentsState,
  data: StreamText,
  isAppend: boolean,
  now: number,
): AgentsState {
  const key = streamKeyOf(data);
  const previous = agents.streams[key];
  const text = isAppend ? (previous?.text ?? "") + data.text : data.text;
  const stream = { key, agent: data.agent, text, startedAt: previous?.startedAt ?? now };
  return { ...agents, streams: { ...agents.streams, [key]: stream } };
}

/**
 * The slice after one agent event.
 *
 * @param agents The slice now.
 * @param event A parsed agent event.
 * @param now Epoch ms (rides on the action, so the reducer never reads the clock).
 * @param isFinished Whether a finished message already holds this stream key.
 */
export function reduceAgentEvent(
  agents: AgentsState,
  event: AgentEvent,
  now: number,
  isFinished: (key: string) => boolean,
): AgentsState {
  switch (event.type) {
    case "tree": {
      // A removed agent can't be sent to: the composer falls back to main.
      const target = agents.target && hasAgent(event.data, agents.target) ? agents.target : null;
      return { ...agents, tree: event.data, target };
    }
    case "full_auto":
      return { ...agents, fullAuto: event.data.on };
    case "throttled_mode":
      return { ...agents, throttled: event.data };
    case "daemon":
      return { ...agents, daemonUp: event.data.up };
    case "delta":
    case "streaming":
      if (isFinished(streamKeyOf(event.data))) return agents;
      return applyStreamText(agents, event.data, event.type === "delta", now);
    case "approval":
      // The live view replays waiting cards on every connect: one card per id.
      if (agents.approvals.some((card) => card.id === event.data.id)) return agents;
      return { ...agents, approvals: [...agents.approvals, event.data] };
    case "approval_resolved":
      return {
        ...agents,
        approvals: agents.approvals.filter((card) => card.id !== event.data.approvalId),
      };
  }
}

/** The slice once a finished message for `key` arrived: its streamed text is dropped. */
export function finishStream(agents: AgentsState, key: string): AgentsState {
  if (!(key in agents.streams)) return agents;
  const streams = { ...agents.streams };
  delete streams[key];
  return { ...agents, streams };
}
