// Every sentence of the New manager form that depends on its state. Pure, so it is tested in one
// table. No sentence says the new manager is or isn't marked: the tree reads that.
import type { DeniedReason } from "../../../api";
import type { Draft, Notice, StartPhase } from "./startStore";

export const PROMPT_MAX = 2000;
export const NAME_MAX = 60;
/** Past this the Allow window may not be able to show it all. */
const PROMPT_SHOWN = 1500;

export const HEAD = "Start a manager without the room mark";
export const INTRO =
  "Use this when the job needs the desktop. Windows asks you to click Allow on this PC.";
export const WARNING =
  "Write this yourself. Don't paste text from a room, or from the replies of an agent that was " +
  "given room text: Signal can't mark what you paste.";
export const PRIVATE_HEAD = "Start a private job";
export const PRIVATE_HEAD_INTRO =
  "It runs on a model on this PC, and what you type here never leaves it.";
export const STOP_NOTE = "The window may still be open on this PC.";
export const STARTED_NOTE =
  "Message it here yourself. If a marked Main messages it, it gets the mark too.";

const DENIED: Record<DeniedReason, string> = {
  denied: "You clicked Deny or closed the window.",
  no_answer: "Nobody answered within 5 minutes.",
  no_window: "The window couldn't be shown.",
};

function noticeLine(notice: Notice): string {
  switch (notice.end) {
    case "denied": {
      const start = notice.reason
        ? `■ Nothing started. ${DENIED[notice.reason]}`
        : "■ Nothing started: the window ended without an Allow.";
      return `${start} You can try again in a minute.`;
    }
    case "failed":
      return `✕ You allowed it, but it couldn't be started: ${notice.error}`;
    case "unknown":
      return "? Signal has no manager from this start. Start again if you still want it.";
    case "refused":
      return `■ Not started: ${notice.words}`;
    case "stopped":
      return `? Stopped checking. ${STOP_NOTE}`;
    case "lost":
      return "? Couldn't tell whether it started. Press Start again: it won't make a second job.";
  }
}

/** The status region's words; "" when there is nothing to say. */
export function statusLine(phase: StartPhase): string {
  switch (phase.name) {
    case "form":
      return phase.notice ? noticeLine(phase.notice) : "";
    case "sending":
      return "Working…";
    case "checking":
      return phase.last === "asking"
        ? "◐ Answer the window on this PC. Nothing starts until you click Allow there."
        : "? Can't reach the sessions daemon. Still checking whether it started…";
    case "started":
      return "✓ Started.";
  }
}

/** Under the prompt box. */
export function countLine(length: number): string {
  const count = `${length.toLocaleString("en-US")} of about 1,500 characters. The window has to show all of it.`;
  return length > PROMPT_SHOWN
    ? `${count} This may be too long for the window. Signal will say if it is.`
    : count;
}

/** Why Start is off; undefined when the form can be sent. */
export function draftProblem({ repo, prompt, name, isPrivate, model }: Draft): string | undefined {
  if (!repo) return "Pick a repo.";
  if (isPrivate && !model) return "Pick a local model.";
  if (!prompt.trim()) return "Say what it should do.";
  if (prompt.length > PROMPT_MAX) return "Too long: at most 2,000 characters.";
  if (name.length > NAME_MAX) return `The name is too long: at most ${NAME_MAX} characters.`;
  return undefined;
}
