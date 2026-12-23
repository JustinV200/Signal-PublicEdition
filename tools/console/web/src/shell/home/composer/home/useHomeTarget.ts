// Where Home's Send goes: text to the shown agent through the chat sender,
// `/name args` through the server's command route (never raw to main), whose
// readout or "sent" line becomes a local Note on the shown agent's log.
import type { Dispatch } from "react";
import { runCommand, UnauthorizedError } from "../../../../api";
import type { CommandRequest } from "../../../../api";
import { agentLabel, targetAgent, useStore } from "../../../../state";
import type { Sender, StoreAction } from "../../../../state";
import type { CommandMessage, ComposerMessage, ComposerTarget, SendOutcome } from "../seam";
import { localNote } from "../send/localNote";
import { commandRequest } from "../send/slashDraft";
import { NO_AGENT_WORDS } from "../send/useCommandList";

export interface HomeSendContext {
  /** The agent picked in the tree; null means main's log. */
  shown: string | null;
  /** The agent commands run against; null when main isn't running. */
  agentId: string | null;
  sender: Sender;
  dispatch: Dispatch<StoreAction>;
}

/** Words for a framed send, shown on a manager's log (the echo lands in main's). */
function sentWords(request: CommandRequest): string {
  const args = request.args ? ` ${request.args}` : "";
  return `Sent to Main to hand to a manager: /${request.name}${args}`;
}

/** Runs a command; a refusal keeps the draft with its words. @throws {UnauthorizedError} */
async function runHomeCommand(
  message: CommandMessage,
  agentId: string,
  { shown, dispatch }: HomeSendContext,
): Promise<SendOutcome> {
  const request = commandRequest(message, agentId);
  try {
    const outcome = await runCommand(request);
    const text = outcome.kind === "text" ? outcome.text : shown && sentWords(request);
    if (text) dispatch(localNote(text, shown, Date.now()));
    return { kind: "sent" };
  } catch (failure) {
    if (failure instanceof UnauthorizedError) throw failure;
    return { kind: "kept", words: failure instanceof Error ? failure.message : String(failure) };
  }
}

/**
 * Home's send. Text returns at once: a failed chat send shows as a failed log row with its own
 * Retry. A command returns a promise. @throws {UnauthorizedError} from the command route.
 */
export function homeSend(
  message: ComposerMessage,
  context: HomeSendContext,
): SendOutcome | Promise<SendOutcome> {
  if (message.kind === "text") {
    void context.sender.send(message.text, { agent: context.shown, stop: message.stop });
    return { kind: "sent" };
  }
  if (context.agentId === null) return { kind: "kept", words: NO_AGENT_WORDS };
  return runHomeCommand(message, context.agentId, context);
}

/** The agent Home shows, and the id its commands run against. */
export function useHomeAgent() {
  const { state } = useStore();
  const agent = targetAgent(state.agents);
  const agentId = state.agents.target ?? state.agents.tree?.main?.id ?? null;
  return { agent, label: agentLabel(agent), agentId };
}

/**
 * A private job gets a box of its own, so what was typed for it never shows in another agent's
 * box: not after switching, and not when the job is removed and Home falls back to Main.
 */
export function homeDraftKey(isPrivate: boolean, agentId: string | null): string | null {
  return isPrivate ? `private-${agentId}` : null;
}

/** Home's composer target. */
export function useHomeTarget(): ComposerTarget {
  const { state, sender, dispatch } = useStore();
  const { agent, label, agentId } = useHomeAgent();
  const shown = state.agents.target;
  return {
    name: label,
    placeholder: `Message ${label}…`,
    isWorking: agent?.state === "working",
    offReason: null,
    // A private job takes no skills (they go through Main), so `/` offers commands alone.
    ...(agent?.isPrivate && { isPrivate: true, slashOffers: "commands" }),
    draftKey: homeDraftKey(!!agent?.isPrivate, agentId),
    send: (message) => homeSend(message, { shown, agentId, sender, dispatch }),
  };
}
