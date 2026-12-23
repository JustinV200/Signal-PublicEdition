// Optimistic send flow: a local `sending` row appears at once, takes the
// server's id when the POST resolves, and turns `failed` with `[retry]` if
// the request itself fails. Text and actions share one path. A text goes to
// one agent (main by default) through /api/agent/send, queued or as a Stop & send.
import type { Dispatch } from "react";
import { sendAction, sendToAgent, UnauthorizedError } from "../../api";
import type { ActionArgs, ActionName } from "../../api";
import type { LocalMessage, Origin, StoreAction } from "../types";
import { actionLabel } from "./actionLabels";

export interface Sender {
  /**
   * Sends a chat message.
   *
   * @param text What the owner typed.
   * @param to The agent (null or left out: main), and `stop` for a Stop & send.
   */
  send: (text: string, to?: SendTarget) => Promise<void>;
  /** Runs one of the fixed actions through the backend. */
  runAction: (action: ActionName, args?: ActionArgs) => Promise<void>;
  /** Re-sends a failed message's origin as a new message. */
  retry: (origin: Origin) => Promise<void>;
}

/**
 * What Retry re-sends for a failed row: its local origin, or for a replayed
 * chat row (no origin) its text; undefined for a replayed action row.
 */
export function retryOrigin(message: LocalMessage): Origin | undefined {
  if (message.origin) return message.origin;
  if (message.kind !== "chat") return undefined;
  return { kind: "text", text: message.text, agent: message.agent ?? null, stop: false };
}

/** Where a chat message goes: an agent's id (null: main), and whether it is a Stop & send. */
export interface SendTarget {
  agent: string | null;
  stop?: boolean;
}

let localCounter = 0;

function localId(): string {
  localCounter += 1;
  return `local-${Date.now()}-${localCounter}`;
}

function postOrigin(origin: Origin): Promise<{ id: string }> {
  if (origin.kind === "action") return sendAction(origin.action, origin.args);
  const mode = origin.stop ? "stop" : "queue";
  return sendToAgent({ text: origin.text, agent: origin.agent, mode });
}

function describe(origin: Origin): Pick<LocalMessage, "text" | "kind" | "agent"> {
  return origin.kind === "text"
    ? { text: origin.text, kind: "chat", agent: origin.agent ?? undefined }
    : { text: actionLabel(origin.action, origin.args), kind: "action" };
}

/** Builds the sender bound to the store's dispatch. */
export function createSender(dispatch: Dispatch<StoreAction>): Sender {
  async function deliver(origin: Origin): Promise<void> {
    const tempId = localId();
    dispatch({
      type: "sendStarted",
      message: {
        id: tempId,
        role: "you",
        at: Date.now(),
        delivery: "sending",
        origin,
        ...describe(origin),
      },
    });
    try {
      const { id } = await postOrigin(origin);
      dispatch({ type: "sendAccepted", tempId, id });
    } catch (error) {
      if (error instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
      const message = error instanceof Error ? error.message : String(error);
      dispatch({ type: "sendFailed", tempId, error: message });
    }
  }

  return {
    send: (text, to) =>
      deliver({ kind: "text", text, agent: to?.agent ?? null, stop: to?.stop ?? false }),
    runAction: (action, args) => deliver({ kind: "action", action, args }),
    retry: (origin) => deliver(origin),
  };
}
